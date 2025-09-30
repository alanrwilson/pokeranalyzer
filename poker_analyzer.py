#!/usr/bin/env python3
"""
Poker Hand Analyzer GUI
Comprehensive poker statistics and analysis tool
"""


import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import pandas as pd
from datetime import datetime, timedelta
import logging
from typing import Dict, Optional
import threading
from queue import Queue

# Import our custom modules
from poker_database import PokerDatabase, PokerStatsQuery, HeroAnalysisQuery, HandBrowserQuery, RiverAnalysisQuery
from poker_widgets import HandDetailWindow, FilterFrame, DataTable, ProgressDialog

try:
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.figure import Figure
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False


class PokerAnalyzerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Poker Hand Analyzer")
        self.root.geometry("1200x800")

        # Database connection
        self.db_connection_string = ""
        self.db = None

        # Queue for thread communication
        self.queue = Queue()

        # Setup logging
        self.setup_logging()

        # Create main interface
        self.create_widgets()

        # Start checking for messages
        self.check_queue()

    def setup_logging(self):
        """Setup logging for the application."""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)

    def create_widgets(self):
        """Create the main GUI widgets."""
        # Create main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # Database connection frame
        self.create_connection_frame(main_frame)

        # Create notebook (tabbed interface)
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.grid(row=1, column=0, columnspan=3, sticky=(tk.W, tk.E, tk.N, tk.S), pady=10)

        # Create tabs
        self.create_overview_tab()
        self.create_hero_analysis_tab()
        self.create_hand_browser_tab()
        self.create_river_analysis_tab()
        self.create_action_patterns_tab()

        # Configure grid weights
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        main_frame.grid_rowconfigure(1, weight=1)
        main_frame.grid_columnconfigure(0, weight=1)

    def create_connection_frame(self, parent):
        """Create database connection frame."""
        conn_frame = ttk.LabelFrame(parent, text="Database Connection", padding="10")
        conn_frame.grid(row=0, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 10))

        # Connection fields
        ttk.Label(conn_frame, text="Host:").grid(row=0, column=0, sticky=tk.W)
        self.host_var = tk.StringVar(value="localhost")
        ttk.Entry(conn_frame, textvariable=self.host_var, width=15).grid(row=0, column=1, padx=5)

        ttk.Label(conn_frame, text="Port:").grid(row=0, column=2, sticky=tk.W, padx=(20,0))
        self.port_var = tk.StringVar(value="5432")
        ttk.Entry(conn_frame, textvariable=self.port_var, width=8).grid(row=0, column=3, padx=5)

        ttk.Label(conn_frame, text="Database:").grid(row=0, column=4, sticky=tk.W, padx=(20,0))
        self.db_name_var = tk.StringVar(value="postgres")
        ttk.Entry(conn_frame, textvariable=self.db_name_var, width=15).grid(row=0, column=5, padx=5)

        ttk.Label(conn_frame, text="User:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.user_var = tk.StringVar(value="postgres")
        ttk.Entry(conn_frame, textvariable=self.user_var, width=15).grid(row=1, column=1, padx=5)

        ttk.Label(conn_frame, text="Password:").grid(row=1, column=2, sticky=tk.W, padx=(20,0))
        self.password_var = tk.StringVar(value="manager1")
        password_entry = ttk.Entry(conn_frame, textvariable=self.password_var, width=15, show="*")
        password_entry.grid(row=1, column=3, padx=5)
        password_entry.bind("<Return>", lambda e: self.connect_database())

        # Connection buttons
        ttk.Button(conn_frame, text="Connect", command=self.connect_database).grid(row=1, column=4, padx=(20,5))
        ttk.Button(conn_frame, text="Refresh", command=self.refresh_data).grid(row=1, column=5, padx=5)

        # Connection status
        self.connection_status = tk.StringVar(value="Not connected")
        status_label = ttk.Label(conn_frame, textvariable=self.connection_status, foreground="red")
        status_label.grid(row=0, column=6, padx=(20,0), sticky=tk.W)

    def create_overview_tab(self):
        """Create the overview statistics tab."""
        overview_frame = ttk.Frame(self.notebook)
        self.notebook.add(overview_frame, text="Overview")

        # Create scrollable frame
        canvas = tk.Canvas(overview_frame)
        scrollbar = ttk.Scrollbar(overview_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)

        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Overall statistics frame
        stats_frame = ttk.LabelFrame(scrollable_frame, text="Overall Statistics", padding="10")
        stats_frame.pack(fill="x", padx=10, pady=5)

        # Create labels for statistics
        self.overview_labels = {}
        stats_labels = [
            ("total_hands", "Total Hands:"),
            ("hero_hands", "Hero Hands:"),
            ("total_profit", "Total Profit:"),
            ("avg_profit_per_hand", "Avg Profit/Hand:"),
            ("avg_pot_size", "Average Pot Size:"),
            ("tables_played", "Tables Played:"),
            ("date_range", "Date Range:")
        ]

        for i, (key, label_text) in enumerate(stats_labels):
            ttk.Label(stats_frame, text=label_text).grid(row=i, column=0, sticky=tk.W, pady=2)
            value_label = ttk.Label(stats_frame, text="--", font=("Arial", 10, "bold"))
            value_label.grid(row=i, column=1, sticky=tk.W, padx=(10, 0), pady=2)
            self.overview_labels[key] = value_label

        # Street statistics frame
        street_frame = ttk.LabelFrame(scrollable_frame, text="Performance by Street", padding="10")
        street_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # Street statistics treeview
        columns = ("Street", "Hands", "Wins", "Losses", "Total Result", "Avg Result")
        self.street_tree = ttk.Treeview(street_frame, columns=columns, show="headings", height=6)

        for col in columns:
            self.street_tree.heading(col, text=col)
            self.street_tree.column(col, width=100, anchor="center")

        self.street_tree.pack(fill="both", expand=True)

        # Add scrollbar for treeview
        street_scrollbar = ttk.Scrollbar(street_frame, orient="vertical", command=self.street_tree.yview)
        self.street_tree.configure(yscrollcommand=street_scrollbar.set)
        street_scrollbar.pack(side="right", fill="y")

    def create_hero_analysis_tab(self):
        """Create the Hero analysis tab."""
        hero_frame = ttk.Frame(self.notebook)
        self.notebook.add(hero_frame, text="Hero Analysis")

        # Hero summary frame
        summary_frame = ttk.LabelFrame(hero_frame, text="Hero Summary", padding="10")
        summary_frame.pack(fill="x", padx=10, pady=5)

        # Create labels for hero statistics
        self.hero_labels = {}
        hero_stats_labels = [
            ("total_hands", "Total Hands:"),
            ("winning_hands", "Winning Hands:"),
            ("losing_hands", "Losing Hands:"),
            ("win_rate", "Win Rate:"),
            ("total_profit", "Total Profit:"),
            ("avg_profit_per_hand", "Avg Profit/Hand:"),
            ("biggest_win", "Biggest Win:"),
            ("biggest_loss", "Biggest Loss:")
        ]

        for i, (key, label_text) in enumerate(hero_stats_labels):
            row = i // 2
            col = (i % 2) * 2
            ttk.Label(summary_frame, text=label_text).grid(row=row, column=col, sticky=tk.W, pady=2)
            value_label = ttk.Label(summary_frame, text="--", font=("Arial", 10, "bold"))
            value_label.grid(row=row, column=col+1, sticky=tk.W, padx=(10, 20), pady=2)
            self.hero_labels[key] = value_label

        # Starting hands performance frame
        hands_frame = ttk.LabelFrame(hero_frame, text="Top Starting Hands Performance", padding="10")
        hands_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # Starting hands treeview
        hands_columns = ("Hole Cards", "Hands", "Wins", "Total Profit", "Avg Profit", "Win Rate")
        self.hands_tree = ttk.Treeview(hands_frame, columns=hands_columns, show="headings", height=12)

        for col in hands_columns:
            self.hands_tree.heading(col, text=col)
            self.hands_tree.column(col, width=100, anchor="center")

        self.hands_tree.pack(fill="both", expand=True)

        # Chart frame (if matplotlib available)
        if MATPLOTLIB_AVAILABLE:
            chart_frame = ttk.LabelFrame(hero_frame, text="Profit Over Time", padding="10")
            chart_frame.pack(fill="both", expand=True, padx=10, pady=5)

            self.profit_chart_frame = chart_frame

    def create_hand_browser_tab(self):
        """Create the hand browser tab."""
        browser_frame = ttk.Frame(self.notebook)
        self.notebook.add(browser_frame, text="Hand Browser")

        # Filter frame using custom widget
        self.hand_filter_frame = FilterFrame(browser_frame, "Hand Filters", self.apply_hand_filters)
        self.hand_filter_frame.pack(fill="x", padx=10, pady=5)

        # Hands list frame
        list_frame = ttk.LabelFrame(browser_frame, text="Hands List", padding="10")
        list_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # Control buttons
        button_frame = ttk.Frame(list_frame)
        button_frame.pack(fill="x", pady=(0, 10))

        ttk.Button(button_frame, text="Refresh", command=self.refresh_hand_list).pack(side="left", padx=5)
        ttk.Button(button_frame, text="Export CSV", command=self.export_hands_csv).pack(side="left", padx=5)
        ttk.Button(button_frame, text="Show Details", command=self.show_selected_hand_details).pack(side="left", padx=5)

        # Hands data table using custom widget
        list_columns = ["Date", "Hole Cards", "Board", "Result", "Pot Size", "Players", "Type"]
        self.hands_table = DataTable(list_frame, list_columns)
        self.hands_table.pack(fill="both", expand=True)

        # Bind double-click to show hand details
        self.hands_table.tree.bind("<Double-1>", self.show_hand_details)

    def create_river_analysis_tab(self):
        """Create the river analysis tab."""
        river_frame = ttk.Frame(self.notebook)
        self.notebook.add(river_frame, text="River Analysis")

        # River summary frame
        river_summary_frame = ttk.LabelFrame(river_frame, text="River Performance Summary", padding="10")
        river_summary_frame.pack(fill="x", padx=10, pady=5)

        # Create labels for river statistics
        self.river_labels = {}
        river_stats_labels = [
            ("total_river_hands", "Total River Hands:"),
            ("showdown_hands", "Showdown Hands:"),
            ("folded_hands", "Folded on River:"),
            ("showdown_wins", "Showdown Wins:"),
            ("showdown_losses", "Showdown Losses:"),
            ("showdown_profit", "Showdown Profit:"),
            ("fold_losses", "Fold Losses:")
        ]

        for i, (key, label_text) in enumerate(river_stats_labels):
            row = i // 2
            col = (i % 2) * 2
            ttk.Label(river_summary_frame, text=label_text).grid(row=row, column=col, sticky=tk.W, pady=2)
            value_label = ttk.Label(river_summary_frame, text="--", font=("Arial", 10, "bold"))
            value_label.grid(row=row, column=col+1, sticky=tk.W, padx=(10, 20), pady=2)
            self.river_labels[key] = value_label

        # River hands list frame
        river_list_frame = ttk.LabelFrame(river_frame, text="River Hands", padding="10")
        river_list_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # Filter buttons
        button_frame = ttk.Frame(river_list_frame)
        button_frame.pack(fill="x", pady=(0, 10))

        ttk.Button(button_frame, text="All Hands", command=lambda: self.load_river_hands('all')).pack(side="left", padx=5)
        ttk.Button(button_frame, text="Wins Only", command=lambda: self.load_river_hands('wins')).pack(side="left", padx=5)
        ttk.Button(button_frame, text="Losses Only", command=lambda: self.load_river_hands('losses')).pack(side="left", padx=5)

        # River hands treeview
        river_columns = ("Date", "Hole Cards", "Board", "Result", "Pot Size", "Hand Description", "Type")
        self.river_tree = ttk.Treeview(river_list_frame, columns=river_columns, show="headings", height=12)

        for col in river_columns:
            # Add sort command for Result column
            if col == "Result":
                self.river_tree.heading(col, text=col, command=lambda: self.sort_river_by_result())
            else:
                self.river_tree.heading(col, text=col)

            if col == "Date":
                self.river_tree.column(col, width=120, anchor="center")
            elif col in ["Hole Cards", "Board"]:
                self.river_tree.column(col, width=120, anchor="center")
            elif col == "Hand Description":
                self.river_tree.column(col, width=200, anchor="w")
            else:
                self.river_tree.column(col, width=80, anchor="center")

        self.river_tree.pack(fill="both", expand=True)

        # Bind double-click to show hand details
        self.river_tree.bind("<Double-1>", self.show_river_hand_details)

        # Store river hands data for lookups and sort state
        self.river_hands_data = pd.DataFrame()
        self.river_sort_reverse = False

    def create_action_patterns_tab(self):
        """Create the action patterns analysis tab."""
        patterns_frame = ttk.Frame(self.notebook)
        self.notebook.add(patterns_frame, text="Action Patterns")

        # Instructions frame
        info_frame = ttk.LabelFrame(patterns_frame, text="About", padding="10")
        info_frame.pack(fill="x", padx=10, pady=5)
        ttk.Label(info_frame, text="This tab shows Hero's action patterns by street, comparing wins vs losses for each action type.").pack()

        # Street selector frame
        selector_frame = ttk.Frame(patterns_frame)
        selector_frame.pack(fill="x", padx=10, pady=5)

        ttk.Label(selector_frame, text="Filter by street:").pack(side="left", padx=5)
        self.action_street_filter = tk.StringVar(value="All")
        streets = ["All", "preflop", "flop", "turn", "river"]
        for street in streets:
            ttk.Radiobutton(selector_frame, text=street.title(), variable=self.action_street_filter,
                          value=street, command=self.filter_action_patterns).pack(side="left", padx=5)

        # Action patterns by street frame
        patterns_list_frame = ttk.LabelFrame(patterns_frame, text="Action Patterns by Street", padding="10")
        patterns_list_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # Patterns treeview
        pattern_columns = ("Street", "Action", "Result", "Count", "Avg Result", "Total Result")
        self.patterns_tree = ttk.Treeview(patterns_list_frame, columns=pattern_columns, show="headings", height=20)

        for col in pattern_columns:
            self.patterns_tree.heading(col, text=col)
            if col == "Street":
                self.patterns_tree.column(col, width=100, anchor="center")
            elif col == "Action":
                self.patterns_tree.column(col, width=100, anchor="center")
            elif col == "Result":
                self.patterns_tree.column(col, width=80, anchor="center")
            elif col == "Count":
                self.patterns_tree.column(col, width=80, anchor="center")
            else:
                self.patterns_tree.column(col, width=120, anchor="center")

        # Add scrollbar
        patterns_scrollbar = ttk.Scrollbar(patterns_list_frame, orient="vertical", command=self.patterns_tree.yview)
        self.patterns_tree.configure(yscrollcommand=patterns_scrollbar.set)

        self.patterns_tree.pack(side="left", fill="both", expand=True)
        patterns_scrollbar.pack(side="right", fill="y")

        # Store patterns data for filtering
        self.action_patterns_data = pd.DataFrame()

    def get_connection_string(self):
        """Build database connection string."""
        return (f"host={self.host_var.get()} port={self.port_var.get()} "
                f"dbname={self.db_name_var.get()} user={self.user_var.get()} "
                f"password={self.password_var.get()}")

    def connect_database(self):
        """Connect to the database."""
        try:
            self.db_connection_string = self.get_connection_string()
            self.db = PokerDatabase(self.db_connection_string)

            success, message = self.db.test_connection()

            if success:
                self.connection_status.set("Connected ✓")
                messagebox.showinfo("Success", message)
                # Load initial data
                self.refresh_data()
            else:
                self.connection_status.set("Connection failed")
                messagebox.showerror("Connection Error", message)

        except Exception as e:
            self.connection_status.set("Connection failed")
            messagebox.showerror("Error", f"Failed to connect: {str(e)}")

    def refresh_data(self):
        """Refresh all data in the application."""
        if not self.db:
            messagebox.showwarning("Warning", "Please connect to database first.")
            return

        # Start data loading in background thread
        thread = threading.Thread(target=self.load_all_data, daemon=True)
        thread.start()

    def load_all_data(self):
        """Load all data from database (runs in background thread)."""
        try:
            # Load overview data
            stats_query = PokerStatsQuery(self.db_connection_string)
            overview_stats = stats_query.get_overall_stats()
            street_stats = stats_query.get_street_statistics()

            # Load hero data
            hero_query = HeroAnalysisQuery(self.db_connection_string)
            hero_summary = hero_query.get_hero_summary()
            starting_hands = hero_query.get_starting_hands_performance()
            action_patterns = hero_query.get_action_patterns_by_street()

            # Load river data
            river_query = RiverAnalysisQuery(self.db_connection_string)
            river_summary = river_query.get_river_summary()

            # Load hand browser data
            browser_query = HandBrowserQuery(self.db_connection_string)
            hands_list = browser_query.get_hands_list(limit=50)

            # Send data to main thread
            self.queue.put(('data_loaded', {
                'overview_stats': overview_stats,
                'street_stats': street_stats,
                'hero_summary': hero_summary,
                'starting_hands': starting_hands,
                'river_summary': river_summary,
                'hands_list': hands_list,
                'action_patterns': action_patterns
            }))

        except Exception as e:
            self.queue.put(('error', f"Failed to load data: {str(e)}"))

    def check_queue(self):
        """Check for messages from background threads."""
        try:
            while True:
                msg_type, data = self.queue.get_nowait()

                if msg_type == 'data_loaded':
                    self.update_overview_tab(data['overview_stats'], data['street_stats'])
                    self.update_hero_tab(data['hero_summary'], data['starting_hands'])
                    self.update_river_tab(data['river_summary'])
                    self.update_hand_browser(data['hands_list'])
                    self.update_action_patterns_tab(data['action_patterns'])

                elif msg_type == 'error':
                    messagebox.showerror("Error", data)

        except:
            pass  # Queue is empty

        # Schedule next check
        self.root.after(100, self.check_queue)

    def update_overview_tab(self, stats: Dict, street_df: pd.DataFrame):
        """Update the overview tab with new data."""
        # Update overview statistics
        for key, label in self.overview_labels.items():
            if key in stats:
                value = stats[key]
                if key == 'date_range' and stats.get('first_hand') and stats.get('last_hand'):
                    first = stats['first_hand'].strftime('%Y-%m-%d') if stats['first_hand'] else 'N/A'
                    last = stats['last_hand'].strftime('%Y-%m-%d') if stats['last_hand'] else 'N/A'
                    label.config(text=f"{first} to {last}")
                elif key in ['total_profit', 'avg_profit_per_hand', 'avg_pot_size']:
                    label.config(text=f"${value:.2f}")
                else:
                    label.config(text=str(value))

        # Update street statistics
        for item in self.street_tree.get_children():
            self.street_tree.delete(item)

        for _, row in street_df.iterrows():
            self.street_tree.insert("", "end", values=(
                row['street'],
                row['hands'],
                row['wins'],
                row['losses'],
                f"${row['total_result']:.2f}",
                f"${row['avg_result']:.2f}"
            ))

    def update_hero_tab(self, summary: Dict, hands_df: pd.DataFrame):
        """Update the hero analysis tab with new data."""
        # Update hero summary
        for key, label in self.hero_labels.items():
            if key in summary:
                value = summary[key]
                if key == 'win_rate':
                    label.config(text=f"{value:.1f}%")
                elif key in ['total_profit', 'avg_profit_per_hand', 'biggest_win', 'biggest_loss']:
                    label.config(text=f"${value:.2f}")
                else:
                    label.config(text=str(value))

        # Update starting hands
        for item in self.hands_tree.get_children():
            self.hands_tree.delete(item)

        for _, row in hands_df.iterrows():
            self.hands_tree.insert("", "end", values=(
                row['hole_cards'],
                row['hands_played'],
                row['wins'],
                f"${row['total_profit']:.2f}",
                f"${row['avg_profit']:.2f}",
                f"{row['win_rate']:.1f}%"
            ))

    def update_river_tab(self, summary: Dict):
        """Update the river analysis tab with new data."""
        for key, label in self.river_labels.items():
            if key in summary:
                value = summary[key]
                if key in ['showdown_profit', 'fold_losses']:
                    label.config(text=f"${value:.2f}")
                else:
                    label.config(text=str(value))

        # Load all river hands by default
        self.load_river_hands('all')

    def update_hand_browser(self, hands_df: pd.DataFrame):
        """Update the hand browser tab with new data."""
        # Prepare data for the table
        if not hands_df.empty:
            display_df = hands_df.copy()

            # Format columns for display
            display_df['Date'] = display_df['game_timestamp'].apply(
                lambda x: x.strftime('%Y-%m-%d %H:%M') if pd.notna(x) else 'N/A'
            )
            display_df['Hole Cards'] = display_df.get('hole_cards', '').fillna('')
            display_df['Board'] = display_df.get('board_cards', '').fillna('')
            display_df['Result'] = display_df['net_result'].apply(lambda x: f"${x:.2f}")
            display_df['Pot Size'] = display_df['pot_size'].apply(lambda x: f"${x:.2f}")
            display_df['Players'] = display_df['total_players']
            display_df['Type'] = display_df['result_type']

            # Select only display columns
            display_columns = ['Date', 'Hole Cards', 'Board', 'Result', 'Pot Size', 'Players', 'Type']
            display_df = display_df[display_columns]

            # Load into the table widget
            self.hands_table.load_data(display_df)
        else:
            # Load empty dataframe
            self.hands_table.load_data(pd.DataFrame())

    def load_river_hands(self, result_type='all'):
        """Load river hands data."""
        if not self.db:
            return

        def load_data():
            try:
                river_query = RiverAnalysisQuery(self.db_connection_string)
                river_hands = river_query.get_river_hands(result_type)
                self.queue.put(('river_hands_loaded', river_hands))
            except Exception as e:
                self.queue.put(('error', f"Failed to load river hands: {str(e)}"))

        # Check for river hands data in queue
        def check_river_queue():
            try:
                while True:
                    msg_type, data = self.queue.get_nowait()
                    if msg_type == 'river_hands_loaded':
                        self.update_river_hands_list(data)
                        return
            except:
                pass
            self.root.after(100, check_river_queue)

        thread = threading.Thread(target=load_data, daemon=True)
        thread.start()
        check_river_queue()

    def update_river_hands_list(self, hands_df: pd.DataFrame):
        """Update the river hands list."""
        # Store the data for later lookups
        self.river_hands_data = hands_df

        for item in self.river_tree.get_children():
            self.river_tree.delete(item)

        for idx, row in hands_df.iterrows():
            date_str = row['game_timestamp'].strftime('%Y-%m-%d %H:%M') if pd.notna(row['game_timestamp']) else 'N/A'
            # Store the index in the item's tags so we can retrieve it later
            item_id = self.river_tree.insert("", "end", values=(
                date_str,
                row.get('hole_cards', ''),
                row.get('board_cards', ''),
                f"${row['net_result']:.2f}",
                f"${row['pot_size']:.2f}",
                row.get('final_hand', '')[:50] + '...' if len(str(row.get('final_hand', ''))) > 50 else row.get('final_hand', ''),
                row['result_type']
            ), tags=(str(idx),))

    def apply_hand_filters(self, filters: Dict):
        """Apply filters to hand browser."""
        if not self.db:
            messagebox.showwarning("Warning", "Please connect to database first.")
            return

        def load_filtered_data():
            try:
                browser_query = HandBrowserQuery(self.db_connection_string)
                filtered_hands = browser_query.get_hands_list(limit=200, filters=filters)
                self.queue.put(('filtered_hands_loaded', filtered_hands))
            except Exception as e:
                self.queue.put(('error', f"Failed to load filtered hands: {str(e)}"))

        # Show progress dialog
        progress = ProgressDialog(self.root, "Applying Filters...")

        def check_filter_queue():
            try:
                while True:
                    msg_type, data = self.queue.get_nowait()
                    if msg_type == 'filtered_hands_loaded':
                        progress.close()
                        self.update_hand_browser(data)
                        return
                    elif msg_type == 'error':
                        progress.close()
                        messagebox.showerror("Error", data)
                        return
            except:
                pass
            self.root.after(100, check_filter_queue)

        thread = threading.Thread(target=load_filtered_data, daemon=True)
        thread.start()
        check_filter_queue()

    def refresh_hand_list(self):
        """Refresh the hand list without filters."""
        if not self.db:
            messagebox.showwarning("Warning", "Please connect to database first.")
            return

        # Clear filters and reload
        self.hand_filter_frame.clear_filters()
        self.apply_hand_filters({})

    def export_hands_csv(self):
        """Export current hands to CSV."""
        from tkinter import filedialog
        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if filename:
            try:
                self.hands_table.export_to_csv(filename)
            except Exception as e:
                messagebox.showerror("Error", f"Failed to export: {str(e)}")

    def show_selected_hand_details(self):
        """Show details for the selected hand."""
        selected = self.hands_table.get_selected_row()
        if not selected:
            messagebox.showwarning("Warning", "Please select a hand first.")
            return

        # Extract hand ID from the data (we need to modify this to include hand_id)
        messagebox.showinfo("Info", "Hand details feature coming soon!")

    def show_hand_details(self, event):
        """Show detailed view of selected hand (double-click handler)."""
        self.show_selected_hand_details()

    def show_river_hand_details(self, event):
        """Show detailed view of selected river hand (double-click handler)."""
        # Get selected item
        selected = self.river_tree.selection()
        if not selected:
            return

        # Get the index from tags
        tags = self.river_tree.item(selected[0], 'tags')
        if not tags:
            return

        try:
            idx = int(tags[0])
            hand_row = self.river_hands_data.iloc[idx]
            hand_id = hand_row['hand_id']

            # Fetch full hand details in background thread
            def load_hand_details():
                try:
                    browser_query = HandBrowserQuery(self.db_connection_string)
                    hand_details = browser_query.get_hand_details(hand_id)
                    self.queue.put(('hand_details_loaded', hand_details))
                except Exception as e:
                    self.queue.put(('error', f"Failed to load hand details: {str(e)}"))

            def check_hand_details_queue():
                try:
                    while True:
                        msg_type, data = self.queue.get_nowait()
                        if msg_type == 'hand_details_loaded':
                            HandDetailWindow(self.root, data, f"Hand Details - {hand_id}")
                            return
                        elif msg_type == 'error':
                            messagebox.showerror("Error", data)
                            return
                except:
                    pass
                self.root.after(100, check_hand_details_queue)

            thread = threading.Thread(target=load_hand_details, daemon=True)
            thread.start()
            check_hand_details_queue()

        except Exception as e:
            messagebox.showerror("Error", f"Failed to load hand details: {str(e)}")

    def sort_river_by_result(self):
        """Sort river hands table by Result column."""
        if self.river_hands_data.empty:
            return

        # Toggle sort direction
        self.river_sort_reverse = not self.river_sort_reverse

        # Sort the dataframe by net_result
        sorted_df = self.river_hands_data.sort_values('net_result', ascending=self.river_sort_reverse)

        # Clear and repopulate the tree
        for item in self.river_tree.get_children():
            self.river_tree.delete(item)

        for idx, row in sorted_df.iterrows():
            date_str = row['game_timestamp'].strftime('%Y-%m-%d %H:%M') if pd.notna(row['game_timestamp']) else 'N/A'
            self.river_tree.insert("", "end", values=(
                date_str,
                row.get('hole_cards', ''),
                row.get('board_cards', ''),
                f"${row['net_result']:.2f}",
                f"${row['pot_size']:.2f}",
                row.get('final_hand', '')[:50] + '...' if len(str(row.get('final_hand', ''))) > 50 else row.get('final_hand', ''),
                row['result_type']
            ), tags=(str(idx),))

    def update_action_patterns_tab(self, patterns_df: pd.DataFrame):
        """Update the action patterns tab with new data."""
        # Store the data for filtering
        self.action_patterns_data = patterns_df

        # Display all patterns initially
        self.display_action_patterns(patterns_df)

    def display_action_patterns(self, patterns_df: pd.DataFrame):
        """Display action patterns in the tree."""
        # Clear existing data
        for item in self.patterns_tree.get_children():
            self.patterns_tree.delete(item)

        if patterns_df.empty:
            return

        # Add rows with color coding
        for _, row in patterns_df.iterrows():
            values = (
                row['street'].title(),
                row['action_type'].replace('_', ' ').title(),
                row['result_category'],
                row['action_count'],
                f"${row['avg_result']:.2f}",
                f"${row['total_result']:.2f}"
            )

            # Color code by result category
            if row['result_category'] == 'Win':
                tags = ('win',)
            elif row['result_category'] == 'Loss':
                tags = ('loss',)
            else:
                tags = ('push',)

            self.patterns_tree.insert("", "end", values=values, tags=tags)

        # Configure tag colors
        self.patterns_tree.tag_configure('win', background='#d4edda')
        self.patterns_tree.tag_configure('loss', background='#f8d7da')
        self.patterns_tree.tag_configure('push', background='#fff3cd')

    def filter_action_patterns(self):
        """Filter action patterns by selected street."""
        if self.action_patterns_data.empty:
            return

        street_filter = self.action_street_filter.get()

        if street_filter == "All":
            filtered_df = self.action_patterns_data
        else:
            filtered_df = self.action_patterns_data[self.action_patterns_data['street'] == street_filter]

        self.display_action_patterns(filtered_df)

    def create_profit_chart(self, data: pd.DataFrame):
        """Create profit over time chart."""
        if not MATPLOTLIB_AVAILABLE or data.empty:
            return

        # Clear previous chart
        for widget in self.profit_chart_frame.winfo_children():
            widget.destroy()

        # Create matplotlib figure
        fig = Figure(figsize=(10, 4), dpi=100)
        ax = fig.add_subplot(111)

        # Plot cumulative profit
        ax.plot(data['period'], data['cumulative_profit'], marker='o', linewidth=2)
        ax.set_title('Cumulative Profit Over Time')
        ax.set_xlabel('Date')
        ax.set_ylabel('Profit ($)')
        ax.grid(True, alpha=0.3)

        # Format x-axis dates
        fig.autofmt_xdate()

        # Add chart to GUI
        canvas = FigureCanvasTkAgg(fig, self.profit_chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)


def main():
    """Main function to start the analyzer."""
    root = tk.Tk()
    app = PokerAnalyzerGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()