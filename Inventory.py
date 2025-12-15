import tkinter as tk
from tkinter import ttk, messagebox
import json, os, uuid, hashlib, datetime

DATA_DIR = "data"
USERS_FILE = os.path.join(DATA_DIR, "users.json")
INVENTORY_FILE = os.path.join(DATA_DIR, "inventory.json")
RESERVATIONS_FILE = os.path.join(DATA_DIR, "reservations.json")
LOGS_FILE = os.path.join(DATA_DIR, "logs.json")

def ensure_data_dir():
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)
    for f in [USERS_FILE, INVENTORY_FILE, RESERVATIONS_FILE, LOGS_FILE]:
        if not os.path.exists(f):
            with open(f, "w") as fp:
                json.dump([], fp)

def read_json(path):
    with open(path, "r") as fp:
        return json.load(fp)

def write_json(path, data):
    with open(path, "w") as fp:
        json.dump(data, fp, indent=2)

def now():
    return datetime.datetime.now().isoformat(timespec="seconds")

def hash_pw(pw):
    return hashlib.sha256(pw.encode("utf-8")).hexdigest()

class AuthManager:
    @staticmethod
    def find_user_by_email(email):
        users = read_json(USERS_FILE)
        for u in users:
            if u["email"].lower() == email.lower():
                return u
        return None

    @staticmethod
    def sign_up(name, email, pw, role):
        if role not in ["student", "professor"]:
            raise ValueError("Invalid role")
        if AuthManager.find_user_by_email(email):
            raise ValueError("Email already exists")
        user = {
            "id": str(uuid.uuid4()),
            "name": name,
            "email": email,
            "role": role,
            "passwordHash": hash_pw(pw)
        }
        users = read_json(USERS_FILE)
        users.append(user)
        write_json(USERS_FILE, users)
        return user

    @staticmethod
    def sign_in(email, pw):
        u = AuthManager.find_user_by_email(email)
        if not u or u["passwordHash"] != hash_pw(pw):
            raise ValueError("Invalid credentials")
        return u

    @staticmethod
    def reset_password(email, new_pw):
        users = read_json(USERS_FILE)
        for u in users:
            if u["email"].lower() == email.lower():
                u["passwordHash"] = hash_pw(new_pw)
                write_json(USERS_FILE, users)
                return True
        raise ValueError("Email not found")

class LogManager:
    @staticmethod
    def add(type_, reservationId, actorRole, actorUserId, message):
        logs = read_json(LOGS_FILE)
        logs.append({
            "id": str(uuid.uuid4()),
            "type": type_,
            "reservationId": reservationId,
            "actorRole": actorRole,
            "actorUserId": actorUserId,
            "timestamp": now(),
            "message": message
        })
        write_json(LOGS_FILE, logs)

class InventoryManager:
    @staticmethod
    def list_categories():
        inv = read_json(INVENTORY_FILE)
        return sorted(set(i["category"] for i in inv))

    @staticmethod
    def by_category(cat):
        inv = read_json(INVENTORY_FILE)
        return [i for i in inv if i["category"] == cat]

    @staticmethod
    def get(id_):
        inv = read_json(INVENTORY_FILE)
        for i in inv:
            if i["id"] == id_:
                return i
        return None

class ReservationManager:
    @staticmethod
    def availability_for_item(inventoryId):
        # Available = totalQuantity - sum of approved reservations qty (simple model)
        inv = InventoryManager.get(inventoryId)
        if not inv:
            return 0
        reservations = read_json(RESERVATIONS_FILE)
        used = sum(r["quantity"] for r in reservations
                   if r["inventoryId"] == inventoryId and r["status"] == "approved")
        return max(0, inv["totalQuantity"] - used)

    @staticmethod
    def create(user, inventoryId, quantity, timeBlock):
        inv = InventoryManager.get(inventoryId)
        if not inv:
            raise ValueError("Inventory not found")
        if quantity <= 0:
            raise ValueError("Quantity must be > 0")
        # Allow creating pending even if availability is low; approval will gate it.
        res = {
            "id": str(uuid.uuid4()),
            "userId": user["id"],
            "inventoryId": inventoryId,
            "category": inv["category"],
            "quantity": quantity,
            "timeBlock": timeBlock,
            "status": "pending",
            "createdAt": now()
        }
        reservations = read_json(RESERVATIONS_FILE)
        reservations.append(res)
        write_json(RESERVATIONS_FILE, reservations)
        # Simulate notification to professor
        LogManager.add(
            "reservation_created", res["id"], user["role"], user["id"],
            f"Reservation created by {user['name']} for {inv['name']} x{quantity} at {timeBlock}"
        )
        return res

    @staticmethod
    def list_by_user(userId):
        reservations = read_json(RESERVATIONS_FILE)
        return sorted([r for r in reservations if r["userId"] == userId],
                      key=lambda r: r["createdAt"], reverse=True)

    @staticmethod
    def list_pending():
        reservations = read_json(RESERVATIONS_FILE)
        return [r for r in reservations if r["status"] == "pending"]

    @staticmethod
    def update_status(reservationId, status, actor):
        if status not in ["approved", "rejected"]:
            raise ValueError("Invalid status")
        reservations = read_json(RESERVATIONS_FILE)
        updated = False
        for r in reservations:
            if r["id"] == reservationId:
                r["status"] = status
                updated = True
                # log
                inv = InventoryManager.get(r["inventoryId"])
                LogManager.add(
                    f"reservation_{status}", reservationId, actor["role"], actor["id"],
                    f"{status.capitalize()} by {actor['name']} for {inv['name']} x{r['quantity']} at {r['timeBlock']}"
                )
                break
        if not updated:
            raise ValueError("Reservation not found")
        write_json(RESERVATIONS_FILE, reservations)

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("University Inventory Reservation - PoC")
        self.geometry("920x620")
        self.resizable(False, False)
        self.current_user = None
        container = ttk.Frame(self)
        container.pack(fill="both", expand=True)
        self.frames = {}
        for F in (SignInFrame, SignUpFrame, ForgotPwFrame, StudentHomeFrame,
                  InventoryBrowseFrame, ReserveFrame, HistoryFrame,
                  ProfessorHomeFrame, ApprovalsFrame, LogsFrame):
            frame = F(parent=container, controller=self)
            self.frames[F.__name__] = frame
            frame.grid(row=0, column=0, sticky="nsew")
        self.show("SignInFrame")

    def show(self, name, **kwargs):
        frame = self.frames[name]
        if hasattr(frame, "on_show"):
            frame.on_show(**kwargs)
        frame.tkraise()

    def sign_out(self):
        self.current_user = None
        self.show("SignInFrame")

class BaseFrame(ttk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller

    def header(self, text):
        lbl = ttk.Label(self, text=text, font=("Segoe UI", 16, "bold"))
        lbl.pack(pady=10)

    def nav(self, items):
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=5)
        for label, cb in items:
            ttk.Button(bar, text=label, command=cb).pack(side="left", padx=5)

class SignInFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.header("Sign in")
        form = ttk.Frame(self)
        form.pack(pady=20)
        ttk.Label(form, text="Email").grid(row=0, column=0, sticky="e", padx=5, pady=5)
        ttk.Label(form, text="Password").grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.email = ttk.Entry(form, width=40)
        self.pw = ttk.Entry(form, show="*", width=40)
        self.email.grid(row=0, column=1, padx=5, pady=5)
        self.pw.grid(row=1, column=1, padx=5, pady=5)
        ttk.Button(form, text="Sign in", command=self.do_sign_in).grid(row=2, column=1, sticky="w", pady=10)
        links = ttk.Frame(self)
        links.pack()
        ttk.Button(links, text="Sign up", command=lambda: controller.show("SignUpFrame")).pack(side="left", padx=5)
        ttk.Button(links, text="Forgot password", command=lambda: controller.show("ForgotPwFrame")).pack(side="left", padx=5)

    def do_sign_in(self):
        try:
            user = AuthManager.sign_in(self.email.get(), self.pw.get())
            self.controller.current_user = user
            if user["role"] == "student":
                self.controller.show("StudentHomeFrame")
            else:
                self.controller.show("ProfessorHomeFrame")
        except Exception as e:
            messagebox.showerror("Error", str(e))

class SignUpFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.header("Sign up")
        form = ttk.Frame(self)
        form.pack(pady=20)
        ttk.Label(form, text="Name").grid(row=0, column=0, sticky="e", padx=5, pady=5)
        ttk.Label(form, text="Email").grid(row=1, column=0, sticky="e", padx=5, pady=5)
        ttk.Label(form, text="Password").grid(row=2, column=0, sticky="e", padx=5, pady=5)
        ttk.Label(form, text="Role").grid(row=3, column=0, sticky="e", padx=5, pady=5)
        self.name = ttk.Entry(form, width=40)
        self.email = ttk.Entry(form, width=40)
        self.pw = ttk.Entry(form, show="*", width=40)
        self.role = ttk.Combobox(form, values=["student", "professor"], state="readonly", width=37)
        self.name.grid(row=0, column=1, padx=5, pady=5)
        self.email.grid(row=1, column=1, padx=5, pady=5)
        self.pw.grid(row=2, column=1, padx=5, pady=5)
        self.role.grid(row=3, column=1, padx=5, pady=5)
        ttk.Button(form, text="Create account", command=self.do_signup).grid(row=4, column=1, sticky="w", pady=10)
        ttk.Button(self, text="Back to sign in", command=lambda: controller.show("SignInFrame")).pack()

    def do_signup(self):
        try:
            user = AuthManager.sign_up(self.name.get(), self.email.get(), self.pw.get(), self.role.get())
            messagebox.showinfo("Success", f"Account created for {user['name']}. Please sign in.")
            self.controller.show("SignInFrame")
        except Exception as e:
            messagebox.showerror("Error", str(e))

class ForgotPwFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.header("Reset password")
        form = ttk.Frame(self)
        form.pack(pady=20)
        ttk.Label(form, text="Email").grid(row=0, column=0, sticky="e", padx=5, pady=5)
        ttk.Label(form, text="New password").grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.email = ttk.Entry(form, width=40)
        self.newpw = ttk.Entry(form, show="*", width=40)
        self.email.grid(row=0, column=1, padx=5, pady=5)
        self.newpw.grid(row=1, column=1, padx=5, pady=5)
        ttk.Button(form, text="Reset", command=self.do_reset).grid(row=2, column=1, sticky="w", pady=10)
        ttk.Button(self, text="Back to sign in", command=lambda: controller.show("SignInFrame")).pack()

    def do_reset(self):
        try:
            AuthManager.reset_password(self.email.get(), self.newpw.get())
            messagebox.showinfo("Success", "Password updated. Please sign in.")
            self.controller.show("SignInFrame")
        except Exception as e:
            messagebox.showerror("Error", str(e))

class StudentHomeFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.header("Student dashboard")
        self.nav([
            ("Browse inventory", lambda: controller.show("InventoryBrowseFrame")),
            ("My reservations", lambda: controller.show("HistoryFrame")),
            ("Sign out", controller.sign_out)
        ])
        self.info = ttk.Label(self, text="")
        self.info.pack(pady=10)

    def on_show(self):
        u = self.controller.current_user
        self.info.config(text=f"Welcome, {u['name']} ({u['role']})")

class ProfessorHomeFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.header("Professor dashboard")
        self.nav([
            ("Pending approvals", lambda: controller.show("ApprovalsFrame")),
            ("Reservation logs", lambda: controller.show("LogsFrame")),
            ("Sign out", controller.sign_out)
        ])
        self.info = ttk.Label(self, text="")
        self.info.pack(pady=10)

    def on_show(self):
        u = self.controller.current_user
        self.info.config(text=f"Welcome, {u['name']} ({u['role']})")

class InventoryBrowseFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.header("Inventory availability by category")
        self.nav([
            ("Back", lambda: controller.show("StudentHomeFrame"))
        ])
        top = ttk.Frame(self)
        top.pack(fill="x", pady=5)
        ttk.Label(top, text="Category").pack(side="left", padx=5)
        self.cat = ttk.Combobox(top, values=[], state="readonly", width=40)
        self.cat.pack(side="left", padx=5)
        ttk.Button(top, text="Load", command=self.load_items).pack(side="left", padx=5)
        cols = ("name", "category", "available", "total", "id")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=15)
        for c in cols:
            self.tree.heading(c, text=c.capitalize())
            self.tree.column(c, width=140 if c != "id" else 0, stretch=False)
        self.tree.column("id", width=0, stretch=False)
        self.tree.pack(fill="x", padx=10, pady=10)
        action = ttk.Frame(self)
        action.pack()
        ttk.Button(action, text="Reserve selected", command=self.go_reserve).pack()

    def on_show(self):
        self.cat["values"] = InventoryManager.list_categories()
        if self.cat["values"]:
            self.cat.set(self.cat["values"][0])
            self.load_items()

    def load_items(self):
        self.tree.delete(*self.tree.get_children())
        for i in InventoryManager.by_category(self.cat.get()):
            avail = ReservationManager.availability_for_item(i["id"])
            self.tree.insert("", "end", values=(i["name"], i["category"], avail, i["totalQuantity"], i["id"]))

    def go_reserve(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showerror("Error", "Select an item to reserve")
            return
        item = self.tree.item(sel[0])["values"]
        inv_id = item[4]
        self.controller.show("ReserveFrame", inventoryId=inv_id)

class ReserveFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.header("Reserve inventory")
        self.nav([
            ("Back", lambda: controller.show("InventoryBrowseFrame"))
        ])
        self.inv_label = ttk.Label(self, text="")
        self.inv_label.pack(pady=10)

        form = ttk.Frame(self)
        form.pack(pady=10)
        ttk.Label(form, text="Time block").grid(row=0, column=0, sticky="e", padx=5, pady=5)
        ttk.Label(form, text="Quantity").grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.time_block = ttk.Combobox(form, values=["08:00-10:00", "10:00-12:00", "13:00-15:00", "15:00-17:00"], state="readonly", width=37)
        self.qty = ttk.Entry(form, width=40)
        self.time_block.grid(row=0, column=1, padx=5, pady=5)
        self.qty.grid(row=1, column=1, padx=5, pady=5)
        ttk.Button(form, text="Submit reservation", command=self.do_reserve).grid(row=2, column=1, sticky="w", pady=10)
        self.inv_id = None

    def on_show(self, inventoryId=None):
        self.inv_id = inventoryId
        inv = InventoryManager.get(inventoryId)
        avail = ReservationManager.availability_for_item(inventoryId)
        self.inv_label.config(text=f"Item: {inv['name']} | Category: {inv['category']} | Available: {avail}/{inv['totalQuantity']}")
        self.time_block.set("08:00-10:00")
        self.qty.delete(0, tk.END)
        self.qty.insert(0, "1")

    def do_reserve(self):
        try:
            q = int(self.qty.get())
            res = ReservationManager.create(self.controller.current_user, self.inv_id, q, self.time_block.get())
            messagebox.showinfo("Success", f"Reservation created. Status: {res['status']}")
            self.controller.show("StudentHomeFrame")
        except Exception as e:
            messagebox.showerror("Error", str(e))

class HistoryFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.header("My reservation history")
        self.nav([
            ("Back", lambda: controller.show("StudentHomeFrame"))
        ])
        cols = ("createdAt", "item", "category", "quantity", "timeBlock", "status")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=16)
        for c in cols:
            self.tree.heading(c, text=c.capitalize())
            self.tree.column(c, width=140)
        self.tree.pack(fill="x", padx=10, pady=10)

    def on_show(self):
        self.tree.delete(*self.tree.get_children())
        u = self.controller.current_user
        for r in ReservationManager.list_by_user(u["id"]):
            inv = InventoryManager.get(r["inventoryId"])
            self.tree.insert("", "end", values=(r["createdAt"], inv["name"], r["category"], r["quantity"], r["timeBlock"], r["status"]))

class ApprovalsFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.header("Pending approvals")
        self.nav([
            ("Back", lambda: controller.show("ProfessorHomeFrame"))
        ])
        cols = ("createdAt", "student", "item", "quantity", "timeBlock", "status", "id")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=14)
        for c in cols:
            self.tree.heading(c, text=c.capitalize())
            self.tree.column(c, width=130 if c != "id" else 0, stretch=False)
        self.tree.column("id", width=0, stretch=False)
        self.tree.pack(fill="x", padx=10, pady=10)
        actions = ttk.Frame(self)
        actions.pack(pady=5)
        ttk.Button(actions, text="Approve", command=lambda: self.update_selected("approved")).pack(side="left", padx=5)
        ttk.Button(actions, text="Reject", command=lambda: self.update_selected("rejected")).pack(side="left", padx=5)

    def on_show(self):
        self.tree.delete(*self.tree.get_children())
        pending = ReservationManager.list_pending()
        for r in pending:
            user = AuthManager.find_user_by_email(self._get_user_email(r["userId"]))
            # fallback: fetch real user record
            user = self._get_user(r["userId"])
            inv = InventoryManager.get(r["inventoryId"])
            self.tree.insert("", "end", values=(r["createdAt"], user["name"], inv["name"], r["quantity"], r["timeBlock"], r["status"], r["id"]))

    def _get_user_email(self, userId):
        users = read_json(USERS_FILE)
        for u in users:
            if u["id"] == userId:
                return u["email"]
        return ""

    def _get_user(self, userId):
        users = read_json(USERS_FILE)
        for u in users:
            if u["id"] == userId:
                return u
        return {"name": "Unknown", "email": ""}

    def update_selected(self, status):
        sel = self.tree.selection()
        if not sel:
            messagebox.showerror("Error", "Select a reservation")
            return
        rid = self.tree.item(sel[0])["values"][6]
        try:
            ReservationManager.update_status(rid, status, self.controller.current_user)
            messagebox.showinfo("Success", f"Reservation {status}.")
            self.on_show()
        except Exception as e:
            messagebox.showerror("Error", str(e))

class LogsFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.header("Reservation logs")
        self.nav([
            ("Back", lambda: controller.show("ProfessorHomeFrame"))
        ])
        top = ttk.Frame(self)
        top.pack(fill="x", pady=5)
        ttk.Label(top, text="Filter by date (YYYY-MM-DD)").pack(side="left", padx=5)
        self.date_filter = ttk.Entry(top, width=20)
        self.date_filter.pack(side="left", padx=5)
        ttk.Button(top, text="Apply", command=self.load).pack(side="left", padx=5)

        cols = ("timestamp", "type", "reservationId", "actorRole", "message")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=16)
        for c in cols:
            self.tree.heading(c, text=c.capitalize())
            self.tree.column(c, width=170 if c != "message" else 350)
        self.tree.pack(fill="x", padx=10, pady=10)

    def on_show(self):
        self.date_filter.delete(0, tk.END)
        self.load()

    def load(self):
        self.tree.delete(*self.tree.get_children())
        logs = read_json(LOGS_FILE)
        filter_date = self.date_filter.get().strip()
        for l in sorted(logs, key=lambda x: x["timestamp"], reverse=True):
            if filter_date:
                try:
                    if not l["timestamp"].startswith(filter_date):
                        continue
                except:
                    pass
            self.tree.insert("", "end", values=(l["timestamp"], l["type"], l["reservationId"], l["actorRole"], l["message"]))

def seed_data_if_empty():
    users = read_json(USERS_FILE)
    inventory = read_json(INVENTORY_FILE)
    if not users:
        # Seed one professor
        users.append({
            "id": str(uuid.uuid4()),
            "name": "Prof. Reyes",
            "email": "prof@univ.edu",
            "role": "professor",
            "passwordHash": hash_pw("prof123")
        })
        # Seed one student
        users.append({
            "id": str(uuid.uuid4()),
            "name": "Kris",
            "email": "kris@student.edu",
            "role": "student",
            "passwordHash": hash_pw("student123")
        })
        write_json(USERS_FILE, users)
    if not inventory:
        inventory.extend([
            {"id": str(uuid.uuid4()), "name": "Projector A", "category": "AV Equipment", "totalQuantity": 10},
            {"id": str(uuid.uuid4()), "name": "Laptop B", "category": "Computers", "totalQuantity": 5},
            {"id": str(uuid.uuid4()), "name": "Mic C", "category": "AV Equipment", "totalQuantity": 10},
            {"id": str(uuid.uuid4()), "name": "Lab Kit D", "category": "Lab Equipment", "totalQuantity": 12},
        ])
        write_json(INVENTORY_FILE, inventory)

if __name__ == "__main__":
    ensure_data_dir()
    seed_data_if_empty()
    app = App()
    app.mainloop()
