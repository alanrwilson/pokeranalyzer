#!/usr/bin/env python3
"""
Custom GUI widgets and components for poker analyzer
"""

import tkinter as tk
from tkinter import ttk, messagebox
from typing import Dict, Optional, Callable
import pandas as pd
from datetime import datetime


class HandDetailWindow:
    """Pop-up window to show detailed hand information."""

    def __init__(self, parent, hand_data: Dict, title: str = "Hand Details"):
        self.window = tk.Toplevel(parent)
        self.window.title(title)
        self.window.geometry("800x600")
        self.window.transient(parent)
        self.window.grab_set()

        self.hand_data = hand_data
        self.create_widgets()

    def create_widgets(self):
        """Create the hand detail widgets."""
        main_frame = ttk.Frame(self.window, padding="10")
        main_frame.pack(fill="both", expand=True)

        # Hand info frame
        info_frame = ttk.LabelFrame(main_frame, text="Hand Information", padding="10")
        info_frame.pack(fill="x", pady=(0, 10))

        hand_info = self.hand_data.get('hand_info', {})

        info_labels = [
            ("Hand ID:", hand_info.get('hand_id', 'N/A')),
            ("Timestamp:", hand_info.get('game_timestamp', 'N/A')),
            ("Table:", hand_info.get('table_name', 'N/A')),
            ("Blinds:", f"${hand_info.get('small_blind', 0):.2f}/${hand_info.get('big_blind', 0):.2f}"),
            ("Players:", f"{hand_info.get('total_players', 0)}/{hand_info.get('max_players', 6)}"),
            ("Button:", f"Seat {hand_info.get('button_seat', 0)}"),
            ("Pot Size:", f"${hand_info.get('pot_size', 0):.2f}"),
            ("Rake:", f"${hand_info.get('rake', 0):.2f}"),
            ("Board:", hand_info.get('board_cards', 'N/A'))
        ]

        for i, (label, value) in enumerate(info_labels):
            row = i // 3
            col = (i % 3) * 2
            ttk.Label(info_frame, text=label).grid(row=row, column=col, sticky=tk.W, pady=2)
            ttk.Label(info_frame, text=str(value), font=("Arial", 9, "bold")).grid(
                row=row, column=col+1, sticky=tk.W, padx=(5, 20), pady=2)

        # Players frame
        players_frame = ttk.LabelFrame(main_frame, text="Players", padding="10")
        players_frame.pack(fill="x", pady=(0, 10))

        players_columns = ("Seat", "Player", "Starting Stack", "Ending Stack", "Net Result", "Hole Cards")
        players_tree = ttk.Treeview(players_frame, columns=players_columns, show="headings", height=6)

        for col in players_columns:
            players_tree.heading(col, text=col)
            players_tree.column(col, width=100, anchor="center")

        for player in self.hand_data.get('players', []):
            players_tree.insert("", "end", values=(
                player.get('seat_number', ''),
                player.get('player_name', ''),
                f"${player.get('starting_stack', 0):.2f}",
                f"${player.get('ending_stack', 0):.2f}",
                f"${player.get('net_result', 0):.2f}",
                player.get('hole_cards', '')
            ))

        players_tree.pack(fill="x")

        # Actions frame
        actions_frame = ttk.LabelFrame(main_frame, text="Action Sequence", padding="10")
        actions_frame.pack(fill="both", expand=True, pady=(0, 10))

        actions_text = tk.Text(actions_frame, height=15, wrap=tk.WORD)
        actions_scrollbar = ttk.Scrollbar(actions_frame, orient="vertical", command=actions_text.yview)
        actions_text.configure(yscrollcommand=actions_scrollbar.set)

        # Format actions for display
        current_street = ""
        for action in self.hand_data.get('actions', []):
            street = action.get('street', '').title()
            if street != current_street:
                actions_text.insert(tk.END, f"\n=== {street} ===\n")
                current_street = street

            player = action.get('player_name', '')
            action_type = action.get('action_type', '')
            amount = action.get('amount', 0)

            if action_type in ['bet', 'raise', 'call', 'post_sb', 'post_bb']:
                action_str = f"{player} {action_type}s ${amount:.2f}"
                if action_type == 'raise':
                    total_bet = action.get('total_bet', 0)
                    action_str += f" to ${total_bet:.2f}"
            else:
                action_str = f"{player} {action_type}s"

            actions_text.insert(tk.END, f"{action_str}\n")

        actions_text.config(state=tk.DISABLED)
        actions_text.pack(side="left", fill="both", expand=True)
        actions_scrollbar.pack(side="right", fill="y")

        # Close button
        ttk.Button(main_frame, text="Close", command=self.window.destroy).pack(pady=(10, 0))


class FilterFrame(ttk.LabelFrame):
    """Reusable filter frame for date and criteria filtering."""

    def __init__(self, parent, title="Filters", callback: Optional[Callable] = None):
        super().__init__(parent, text=title, padding="10")
        self.callback = callback
        self.create_widgets()

    def create_widgets(self):
        """Create filter widgets."""
        # Date filters
        ttk.Label(self, text="Start Date (YYYY-MM-DD):").grid(row=0, column=0, sticky=tk.W, pady=2)
        self.start_date_var = tk.StringVar()
        ttk.Entry(self, textvariable=self.start_date_var, width=12).grid(row=0, column=1, padx=5, pady=2)

        ttk.Label(self, text="End Date (YYYY-MM-DD):").grid(row=0, column=2, sticky=tk.W, padx=(20,0), pady=2)
        self.end_date_var = tk.StringVar()
        ttk.Entry(self, textvariable=self.end_date_var, width=12).grid(row=0, column=3, padx=5, pady=2)

        # Result filters
        ttk.Label(self, text="Min Result:").grid(row=1, column=0, sticky=tk.W, pady=2)
        self.min_result_var = tk.StringVar()
        ttk.Entry(self, textvariable=self.min_result_var, width=10).grid(row=1, column=1, padx=5, pady=2)

        ttk.Label(self, text="Max Result:").grid(row=1, column=2, sticky=tk.W, padx=(20,0), pady=2)
        self.max_result_var = tk.StringVar()
        ttk.Entry(self, textvariable=self.max_result_var, width=10).grid(row=1, column=3, padx=5, pady=2)

        # Buttons
        ttk.Button(self, text="Apply Filters", command=self.apply_filters).grid(row=1, column=4, padx=(20,0), pady=2)
        ttk.Button(self, text="Clear Filters", command=self.clear_filters).grid(row=1, column=5, padx=5, pady=2)

    def apply_filters(self):
        """Apply the current filters."""
        if self.callback:
            filters = self.get_filters()
            self.callback(filters)

    def clear_filters(self):
        """Clear all filter fields."""
        self.start_date_var.set("")
        self.end_date_var.set("")
        self.min_result_var.set("")
        self.max_result_var.set("")

    def get_filters(self) -> Dict:
        """Get current filter values."""
        filters = {}

        # Date filters
        if self.start_date_var.get():
            try:
                filters['start_date'] = datetime.strptime(self.start_date_var.get(), '%Y-%m-%d')
            except ValueError:
                messagebox.showerror("Error", "Invalid start date format. Use YYYY-MM-DD")
                return {}

        if self.end_date_var.get():
            try:
                filters['end_date'] = datetime.strptime(self.end_date_var.get(), '%Y-%m-%d')
            except ValueError:
                messagebox.showerror("Error", "Invalid end date format. Use YYYY-MM-DD")
                return {}

        # Result filters
        if self.min_result_var.get():
            try:
                filters['min_result'] = float(self.min_result_var.get())
            except ValueError:
                messagebox.showerror("Error", "Invalid minimum result. Use decimal number.")
                return {}

        if self.max_result_var.get():
            try:
                filters['max_result'] = float(self.max_result_var.get())
            except ValueError:
                messagebox.showerror("Error", "Invalid maximum result. Use decimal number.")
                return {}

        return filters


class SummaryCard(ttk.LabelFrame):
    """Card widget to display summary statistics."""

    def __init__(self, parent, title: str, stats: Dict):
        super().__init__(parent, text=title, padding="10")
        self.stats = stats
        self.labels = {}
        self.create_widgets()

    def create_widgets(self):
        """Create summary card widgets."""
        for i, (key, value) in enumerate(self.stats.items()):
            # Clean up key for display
            display_key = key.replace('_', ' ').title() + ":"

            ttk.Label(self, text=display_key).grid(row=i, column=0, sticky=tk.W, pady=2)
            value_label = ttk.Label(self, text=str(value), font=("Arial", 10, "bold"))
            value_label.grid(row=i, column=1, sticky=tk.W, padx=(10, 0), pady=2)
            self.labels[key] = value_label

    def update_stats(self, new_stats: Dict):
        """Update the statistics displayed."""
        for key, value in new_stats.items():
            if key in self.labels:
                self.labels[key].config(text=str(value))


class DataTable(ttk.Frame):
    """Enhanced treeview with sorting, filtering, and export capabilities."""

    def __init__(self, parent, columns: list, data: pd.DataFrame = None):
        super().__init__(parent)
        self.columns = columns
        self.data = data if data is not None else pd.DataFrame()
        self.create_widgets()

    def create_widgets(self):
        """Create table widgets."""
        # Create treeview
        self.tree = ttk.Treeview(self, columns=self.columns, show="headings")

        # Configure columns
        for col in self.columns:
            self.tree.heading(col, text=col, command=lambda c=col: self.sort_by_column(c))
            self.tree.column(col, width=100, anchor="center")

        # Scrollbars
        v_scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        h_scrollbar = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=v_scrollbar.set, xscrollcommand=h_scrollbar.set)

        # Grid layout
        self.tree.grid(row=0, column=0, sticky="nsew")
        v_scrollbar.grid(row=0, column=1, sticky="ns")
        h_scrollbar.grid(row=1, column=0, sticky="ew")

        # Configure grid weights
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Load initial data
        if not self.data.empty:
            self.load_data(self.data)

    def load_data(self, data: pd.DataFrame):
        """Load data into the table."""
        # Clear existing data
        for item in self.tree.get_children():
            self.tree.delete(item)

        self.data = data

        # Insert new data
        for _, row in data.iterrows():
            values = [row.get(col, '') for col in self.columns]
            self.tree.insert("", "end", values=values)

    def sort_by_column(self, column: str):
        """Sort table by specified column."""
        if self.data.empty or column not in self.data.columns:
            return

        # Toggle sort order
        reverse = getattr(self, f'_sort_{column}_reverse', False)
        self.data = self.data.sort_values(by=column, ascending=not reverse)
        setattr(self, f'_sort_{column}_reverse', not reverse)

        # Reload table
        self.load_data(self.data)

    def get_selected_row(self) -> Optional[Dict]:
        """Get the currently selected row data."""
        selection = self.tree.selection()
        if not selection:
            return None

        item = self.tree.item(selection[0])
        values = item['values']

        if len(values) != len(self.columns):
            return None

        return dict(zip(self.columns, values))

    def export_to_csv(self, filename: str):
        """Export current data to CSV file."""
        if not self.data.empty:
            self.data.to_csv(filename, index=False)
            messagebox.showinfo("Success", f"Data exported to {filename}")
        else:
            messagebox.showwarning("Warning", "No data to export")


class ProgressDialog:
    """Simple progress dialog for long-running operations."""

    def __init__(self, parent, title: str = "Processing..."):
        self.window = tk.Toplevel(parent)
        self.window.title(title)
        self.window.geometry("300x100")
        self.window.transient(parent)
        self.window.grab_set()

        # Center the window
        self.window.update_idletasks()
        x = (self.window.winfo_screenwidth() // 2) - (300 // 2)
        y = (self.window.winfo_screenheight() // 2) - (100 // 2)
        self.window.geometry(f'300x100+{x}+{y}')

        self.create_widgets()

    def create_widgets(self):
        """Create progress dialog widgets."""
        frame = ttk.Frame(self.window, padding="20")
        frame.pack(fill="both", expand=True)

        self.message_var = tk.StringVar(value="Loading...")
        ttk.Label(frame, textvariable=self.message_var).pack(pady=(0, 10))

        self.progress_bar = ttk.Progressbar(frame, mode='indeterminate')
        self.progress_bar.pack(fill="x")
        self.progress_bar.start()

    def update_message(self, message: str):
        """Update the progress message."""
        self.message_var.set(message)

    def close(self):
        """Close the progress dialog."""
        self.progress_bar.stop()
        self.window.destroy()