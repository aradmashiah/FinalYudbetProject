import tkinter as tk
from client import Client

SERVER_IP = "127.0.0.1"  # Change this to the Server's IP address if running on different machines

root = tk.Tk()
root.title("Client-Server Shared Space")
root.geometry("400x500")

# All clients connect identically to the server now. No local ports to configure.
client = Client(root, SERVER_IP)

root.mainloop()