import tkinter as tk
from tkinter import scrolledtext

class ChatUI:
    def __init__(self, root, client):
        self.client = client

        # Create a new floating window linked to the main root
        self.window = tk.Toplevel(root)
        self.window.title("Room Chat")
        self.window.geometry("300x400")

        self.window.transient(root)
        self.window.protocol("WM_DELETE_WINDOW", lambda: self.window.iconify())

        # THE LAYOUT FIX STEP 1: Pack the input frame FIRST and anchor it to the BOTTOM
        input_frame = tk.Frame(self.window)
        input_frame.pack(side=tk.BOTTOM, fill='x', padx=10, pady=(0, 10))

        self.entry = tk.Entry(input_frame, font=("Arial", 12))
        self.entry.pack(side=tk.LEFT, expand=True, fill='x', padx=(0, 5))
        self.entry.bind("<Return>", self.send_message)

        tk.Button(input_frame, text="Send", bg="lightblue", font=("Arial", 10, "bold"), command=self.send_message).pack(side=tk.RIGHT)

        # THE LAYOUT FIX STEP 2: Pack the Chat History SECOND, and shrink its default height
        self.text_area = scrolledtext.ScrolledText(self.window, wrap=tk.WORD, state='disabled', font=("Arial", 10), height=10)
        self.text_area.pack(side=tk.TOP, expand=True, fill='both', padx=10, pady=10)

        # Force Focus after the UI is done drawing
        self.window.after(200, self.force_focus)

    def force_focus(self):
        """Forces the OS to wake up the input box after all other UI is done loading."""
        self.window.lift()
        self.entry.focus_set()
        self.entry.focus_force()

    def send_message(self, event=None):
        msg = self.entry.get().strip()
        if msg:
            # 1. Display it on our own screen first
            self.display_message("You", msg)

            # 2. Send it securely to the room
            try:
                self.client.send_packet(f"MSG:{self.client.client_id}:{msg}")
            except Exception as e:
                print(f"[Chat Error]: {e}")

            # 3. Clear the input box
            self.entry.delete(0, tk.END)

        # Prevent the "Enter" keypress from accidentally triggering other Tkinter buttons
        return "break"

    def display_message(self, sender, msg):
        self.text_area.config(state='normal')

        # Format the text so it looks like "Alice: Hello!"
        self.text_area.insert(tk.END, f"{sender}: {msg}\n")

        # Auto-scroll to the very bottom
        self.text_area.yview(tk.END)
        self.text_area.config(state='disabled')