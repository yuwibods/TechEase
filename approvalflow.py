import os
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from datetime import datetime

DB_NAME = "pup_ers.db"

# --------------------- DATABASE ---------------------

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS Reservation (
        ReservationID INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentName TEXT,
        CourseYearSection TEXT,
        Equipment TEXT,
        Date TEXT,
        Time TEXT,
        Status TEXT,        -- PENDING | ACCEPTED | REJECTED | COMPLETED
        ApprovedDate TEXT,
        RejectionReason TEXT,
        TemplatePath TEXT,
        CreatedAt TEXT
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS Notifications (
        NotificationID INTEGER PRIMARY KEY AUTOINCREMENT,
        User TEXT,
        MessageContent TEXT,
        Timestamp TEXT,
        Status TEXT
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS Logs (
        LogID INTEGER PRIMARY KEY AUTOINCREMENT,
        User TEXT,
        Timestamp TEXT,
        Details TEXT
    )""")

    conn.commit()

    # Insert test data if empty
    cur.execute("SELECT COUNT(*) FROM Reservation")
    if cur.fetchone()[0] == 0:
        cur.execute("""INSERT INTO Reservation 
            (StudentName, CourseYearSection, Equipment, Date, Time, Status, TemplatePath, CreatedAt)
            VALUES (?,?,?,?,?,?,?,?)""",
            ("Maria Clara", "BSIT 3-1", "Projector", "2026-01-05", "10:30-13:30",
             "PENDING", "C:/Users/Public/template.pdf", datetime.now().isoformat()))
        conn.commit()
        notify("Professor", "⚠️ Maria Clara requested Projector on 2026-01-05 10:30-13:30.")

    conn.close()

def log_event(user, details):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("INSERT INTO Logs (User, Timestamp, Details) VALUES (?, ?, ?)",
                (user, datetime.now().isoformat(timespec="seconds"), details))
    conn.commit()
    conn.close()

def notify(user, message):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("INSERT INTO Notifications (User, MessageContent, Timestamp, Status) VALUES (?, ?, ?, ?)",
                (user, message, datetime.now().isoformat(timespec="seconds"), "UNREAD"))
    conn.commit()
    conn.close()

# --------------------- UI APP ---------------------

class AdminApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PUP-ERS | Professor/Admin Panel")
        self.geometry("900x600")

        # Top bar with red dot indicator
        top = tk.Frame(self)
        top.pack(fill="x", pady=5)
        tk.Label(top, text="Notifications", font=("Segoe UI", 12, "bold")).pack(side="left", padx=10)

        self.pending_dot = tk.Canvas(top, width=12, height=12, bg=self.cget("bg"), highlightthickness=0)
        self.pending_dot.pack(side="left")

        # Notifications list
        self.notif_list = tk.Listbox(self, height=6)
        self.notif_list.pack(fill="x", padx=20, pady=5)
        self.notif_list.bind("<Double-1>", self.open_notification)

        # Reservation Table
        tk.Label(self, text="Reservation Requests", font=("Segoe UI", 12, "bold")).pack(pady=(20,5))
        self.table = ttk.Treeview(self, columns=("ID","Student","CYS","Equipment","Date","Time","Status"), show="headings")
        for col in ["ID","Student","CYS","Equipment","Date","Time","Status"]:
            self.table.heading(col, text=col)
            self.table.column(col, width=120, anchor="center")
        self.table.pack(fill="both", expand=True, padx=20, pady=10)

        # Buttons
        btn_frame = tk.Frame(self)
        btn_frame.pack(pady=10)
        tk.Button(btn_frame, text="Approve", bg="#2e7d32", fg="white", command=self.approve_selected).pack(side="left", padx=10)
        tk.Button(btn_frame, text="Reject", bg="#c62828", fg="white", command=self.reject_selected).pack(side="left", padx=10)
        tk.Button(btn_frame, text="View PDF", bg="#1565c0", fg="white", command=self.view_pdf).pack(side="left", padx=10)
        tk.Button(btn_frame, text="Refresh", command=self.refresh_all).pack(side="left", padx=10)

        self.refresh_all()
        self.start_with_notification()

    # ---------- Actions ----------

    def refresh_all(self):
        self.refresh_table()
        self.populate_notifications()
        self.update_pending_dot()

    def refresh_table(self):
        for i in self.table.get_children():
            self.table.delete(i)
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT ReservationID, StudentName, CourseYearSection, Equipment, Date, Time, Status FROM Reservation ORDER BY CreatedAt DESC")
        for row in cur.fetchall():
            self.table.insert("", "end", values=row)
        conn.close()

    def approve_selected(self):
        item = self.table.selection()
        if not item:
            messagebox.showwarning("No selection", "Select a reservation first.")
            return
        rid = self.table.item(item[0])["values"][0]
        self.approve_reservation(rid)

    def reject_selected(self):
        item = self.table.selection()
        if not item:
            messagebox.showwarning("No selection", "Select a reservation first.")
            return
        rid = self.table.item(item[0])["values"][0]
        self.reject_reservation(rid)

    def approve_reservation(self, rid):
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("UPDATE Reservation SET Status=?, ApprovedDate=? WHERE ReservationID=?",
                    ("ACCEPTED", datetime.now().isoformat(timespec="seconds"), rid))
        conn.commit()
        conn.close()
        notify("Student", f"✅ Reservation #{rid} approved.")
        log_event("Professor/Admin", f"Reservation #{rid} approved.")
        self.refresh_all()

    def reject_reservation(self, rid):
        reason = simpledialog.askstring("Rejection Reason", "Enter reason for rejection:")
        if not reason:
            reason = "No reason provided"
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("UPDATE Reservation SET Status=?, RejectionReason=? WHERE ReservationID=?",
                    ("REJECTED", reason, rid))
        conn.commit()
        conn.close()
        notify("Student", f"❌ Reservation #{rid} rejected. Reason: {reason}")
        log_event("Professor/Admin", f"Reservation #{rid} rejected. Reason: {reason}")
        self.refresh_all()

    def view_pdf(self):
        item = self.table.selection()
        if not item:
            messagebox.showwarning("No selection", "Select a reservation first.")
            return
        rid = self.table.item(item[0])["values"][0]
        self.open_pdf(rid)

    def open_pdf(self, rid):
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT TemplatePath FROM Reservation WHERE ReservationID=?", (rid,))
        row = cur.fetchone()
        conn.close()
        if row and row[0]:
            pdf_path = row[0]
            if os.path.exists(pdf_path):
                try:
                    os.startfile(pdf_path)  # Windows
                except AttributeError:
                    import subprocess
                    try:
                        subprocess.call(["open", pdf_path])  # Mac
                    except Exception:
                        subprocess.call(["xdg-open", pdf_path])  # Linux
            else:
                messagebox.showerror("Error", f"PDF file not found: {pdf_path}")
        else:
            messagebox.showinfo("No PDF", "No PDF uploaded for this reservation.")

    # ---------- Notifications ----------

    def populate_notifications(self):
        self.notif_list.delete(0, "end")
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        # Expect notifications to include ReservationID in a separate column normally.
        # For this minimal demo, we’ll attach the latest ReservationID to the message line.
        cur.execute("SELECT Timestamp, MessageContent FROM Notifications ORDER BY Timestamp DESC LIMIT 10")
        notif_rows = cur.fetchall()
        conn.close()

        # Also fetch reservation IDs to pair with notifications in this demo
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT ReservationID FROM Reservation ORDER BY CreatedAt DESC LIMIT 10")
        rid_rows = [r[0] for r in cur.fetchall()]
        conn.close()

        for i, (ts, msg) in enumerate(notif_rows):
            rid_text = f"(Reservation #{rid_rows[i]})" if i < len(rid_rows) else "(Reservation #?)"
            self.notif_list.insert("end", f"{ts} — {msg} {rid_text}")

    def update_pending_dot(self):
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM Reservation WHERE Status='PENDING'")
        count = cur.fetchone()[0]
        conn.close()
        self.pending_dot.delete("all")
        if count > 0:
            self.pending_dot.create_oval(2,2,10,10, fill="red", outline="red")

    def open_notification(self, event):
        selection = self.notif_list.curselection()
        if not selection:
            return
        text = self.notif_list.get(selection[0])

        # Robust parse for "Reservation #<id>"
        rid = None
        if "Reservation #" in text:
            try:
                after = text.split("Reservation #", 1)[1]
                rid_str = ""
                for ch in after:
                    if ch.isdigit():
                        rid_str += ch
                    else:
                        break
                rid = int(rid_str) if rid_str else None
            except Exception:
                rid = None

        if rid is not None:
            self.show_request_popup(rid)
        else:
            messagebox.showinfo("Info", "Could not determine Reservation ID from the notification line.")

    def start_with_notification(self):
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT ReservationID FROM Reservation WHERE Status='PENDING' ORDER BY CreatedAt DESC LIMIT 1")
        row = cur.fetchone()
        conn.close()
        if row:
            self.show_request_popup(row[0])

    def show_request_popup(self, rid):
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("""SELECT StudentName, CourseYearSection, Equipment, Date, Time, Status, TemplatePath
                       FROM Reservation WHERE ReservationID=?""", (rid,))
        rec = cur.fetchone()
        conn.close()

        if not rec:
            messagebox.showerror("Error", f"Reservation #{rid} not found.")
            return

        student, cys, equip, date, time, status, tpl_path = rec

        win = tk.Toplevel(self)
        win.title(f"Pending Request #{rid}")
        win.geometry("460x320")

        tk.Label(win, text=f"Student: {student} ({cys})").pack(anchor="w", padx=12, pady=6)
        tk.Label(win, text=f"Equipment: {equip}").pack(anchor="w", padx=12, pady=6)
        tk.Label(win, text=f"Date/Time: {date} {time}").pack(anchor="w", padx=12, pady=6)
        tk.Label(win, text=f"Status: {status}").pack(anchor="w", padx=12, pady=6)

        pdf_text = tpl_path if tpl_path else "No PDF uploaded"
        tk.Label(win, text=f"PDF: {pdf_text}").pack(anchor="w", padx=12, pady=6)

        btns = tk.Frame(win)
        btns.pack(pady=20)
        tk.Button(btns, text="Open PDF", bg="#1565c0", fg="white",
                  command=lambda: self.open_pdf(rid)).pack(side="left", padx=10)
        tk.Button(btns, text="Approve", bg="#2e7d32", fg="white",
                  command=lambda: (self.approve_reservation(rid), win.destroy())).pack(side="left", padx=10)
        tk.Button(btns, text="Reject", bg="#c62828", fg="white",
                  command=lambda: (self.reject_reservation(rid), win.destroy())).pack(side="left", padx=10)

# --------------------- MAIN ---------------------

if __name__ == "__main__":
    init_db()
    app = AdminApp()
    app.mainloop()
