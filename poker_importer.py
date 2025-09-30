#!/usr/bin/env python3
"""
Poker Hand History Importer
Parses poker hand history files and imports them into PostgreSQL database.
"""

import os
import re
import psycopg2
from datetime import datetime
from typing import List, Dict, Optional, Tuple
import logging
from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import threading
from queue import Queue

@dataclass
class HandData:
    hand_id: str
    game_timestamp: datetime
    small_blind: float
    big_blind: float
    table_name: str
    button_seat: int
    total_players: int
    max_players: int
    pot_size: float
    rake: float
    board_cards: str
    players: List[Dict]
    actions: List[Dict]

class PokerHandParser:
    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def parse_file(self, file_path: str) -> List[HandData]:
        """Parse a poker hand history file and return list of HandData objects."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            hands = []
            hand_blocks = self._split_hands(content)

            for header_and_block in hand_blocks:
                if header_and_block[1].strip():  # Check if block content is not empty
                    hand_data = self._parse_hand_block(header_and_block)
                    if hand_data:
                        hands.append(hand_data)

            self.logger.info(f"Parsed {len(hands)} hands from {file_path}")
            return hands

        except Exception as e:
            self.logger.error(f"Error parsing file {file_path}: {e}")
            return []

    def _split_hands(self, content: str) -> List[Tuple[str, str]]:
        """Split content into individual hand blocks with their headers."""
        # Split by the hand history pattern, but keep the headers
        parts = re.split(r'(\*{5} Hand History For Game [^\*]+ \*{5})', content)

        # Group headers with their corresponding blocks
        hand_blocks = []
        for i in range(1, len(parts), 2):  # Start at 1, step by 2 to get header-block pairs
            if i + 1 < len(parts):
                header = parts[i]
                block = parts[i + 1]
                hand_blocks.append((header, block))

        return hand_blocks

    def _parse_hand_block(self, header_and_block: Tuple[str, str]) -> Optional[HandData]:
        """Parse a single hand block into HandData object."""
        try:
            header, block = header_and_block
            lines = [line.strip() for line in block.split('\n') if line.strip()]

            # Extract hand ID from header
            hand_id_match = re.search(r'Game ([^\*]+)', header)
            if not hand_id_match:
                return None
            hand_id = hand_id_match.group(1).strip()

            # Parse game info line
            game_info = self._parse_game_info(lines[0])
            if not game_info:
                return None

            # Parse table info
            table_info = self._parse_table_info(lines[1])
            if not table_info:
                return None

            # Parse players
            players, actual_total_players = self._parse_players(lines)

            # Parse actions
            actions = self._parse_actions(lines)

            # Parse summary
            summary = self._parse_summary(lines)

            # Update player ending balances and net results from summary
            for player in players:
                player_name = player['name']
                if player_name in summary['player_balances']:
                    player['ending_stack'] = summary['player_balances'][player_name]

                    # Update net result if available
                    net_key = f'{player_name}_net'
                    if net_key in summary['player_balances']:
                        player['net_result'] = summary['player_balances'][net_key]

            # Parse Hero's hole cards
            for line in lines:
                if line.startswith('Dealt to Hero'):
                    cards_match = re.search(r'Dealt to Hero \[ ([^,]+), ([^\]]+) \]', line)
                    if cards_match:
                        hole_cards = f"{cards_match.group(1)},{cards_match.group(2)}"
                        # Find Hero in players and update hole cards
                        for player in players:
                            if player['name'] == 'Hero':
                                player['hole_cards'] = hole_cards
                                break

            return HandData(
                hand_id=hand_id,
                game_timestamp=game_info['timestamp'],
                small_blind=game_info['small_blind'],
                big_blind=game_info['big_blind'],
                table_name=table_info['table_name'],
                button_seat=table_info['button_seat'],
                total_players=actual_total_players,  # Use the actual parsed value
                max_players=table_info['max_players'],
                pot_size=summary.get('pot_size', 0.0),
                rake=summary.get('rake', 0.0),
                board_cards=summary.get('board_cards', ''),
                players=players,
                actions=actions
            )

        except Exception as e:
            self.logger.error(f"Error parsing hand block: {e}")
            return None

    def _parse_game_info(self, line: str) -> Optional[Dict]:
        """Parse game info line: '0.02/0.05 Texas Holdem Game Table (NL) - Mon Jul 21 11:18:33 EDT 2025'"""
        pattern = r'(\d+\.\d+)/(\d+\.\d+) Texas Holdem.*?- (.+)'
        match = re.search(pattern, line)
        if not match:
            return None

        timestamp_str = match.group(3)
        try:
            # First try with timezone
            timestamp = datetime.strptime(timestamp_str, '%a %b %d %H:%M:%S %Z %Y')
        except ValueError:
            try:
                # If timezone parsing fails, try without timezone and add it manually
                # Remove timezone from string: "Mon Jul 21 11:18:33 EDT 2025" -> "Mon Jul 21 11:18:33 2025"
                no_tz = re.sub(r' [A-Z]{3} ', ' ', timestamp_str)
                timestamp = datetime.strptime(no_tz, '%a %b %d %H:%M:%S %Y')
                self.logger.info(f"Parsed timestamp without timezone: {timestamp_str}")
            except ValueError:
                self.logger.warning(f"Could not parse timestamp: {timestamp_str}")
                timestamp = datetime.now()

        return {
            'small_blind': float(match.group(1)),
            'big_blind': float(match.group(2)),
            'timestamp': timestamp
        }

    def _parse_table_info(self, line: str) -> Optional[Dict]:
        """Parse table info line: 'Table Venice 170 (Real Money) -- Seat 3 is the button'"""
        table_match = re.search(r'Table ([^(]+)', line)
        button_match = re.search(r'Seat (\d+) is the button', line)

        if not table_match:
            return None

        return {
            'table_name': table_match.group(1).strip(),
            'button_seat': int(button_match.group(1)) if button_match else 0,
            'total_players': 0,  # Will be calculated from seat lines
            'max_players': 6  # Default assumption
        }

    def _parse_players(self, lines: List[str]) -> Tuple[List[Dict], int]:
        """Parse player seat information."""
        players = []
        total_players = 0

        for line in lines:
            if line.startswith('Total number of players'):
                match = re.search(r'(\d+)/(\d+)', line)
                if match:
                    total_players = int(match.group(1))

            elif line.startswith('Seat '):
                match = re.search(r'Seat (\d+): ([^(]+) \(\$?([0-9.]+)\)', line)
                if match:
                    players.append({
                        'seat': int(match.group(1)),
                        'name': match.group(2).strip(),
                        'starting_stack': float(match.group(3)),
                        'ending_stack': 0.0,  # Will be updated from summary
                        'net_result': 0.0,
                        'hole_cards': '',
                        'final_hand': '',
                        'participated': True,
                        'folded': False
                    })

        return players, total_players

    def _parse_actions(self, lines: List[str]) -> List[Dict]:
        """Parse all actions in the hand."""
        actions = []
        action_sequence = 0
        current_street = 'preflop'

        for line in lines:
            if '** Dealing down cards **' in line:
                current_street = 'preflop'
            elif '** Dealing Flop **' in line:
                current_street = 'flop'
            elif '** Dealing Turn **' in line:
                current_street = 'turn'
            elif '** Dealing River **' in line:
                current_street = 'river'
            elif 'posts small blind' in line:
                match = re.search(r'(\w+) posts small blind \(([0-9.]+)\)', line)
                if match:
                    actions.append({
                        'sequence': action_sequence,
                        'player': match.group(1),
                        'action': 'post_sb',
                        'amount': float(match.group(2)),
                        'total_bet': float(match.group(2)),
                        'street': current_street
                    })
                    action_sequence += 1
            elif 'posts big blind' in line:
                match = re.search(r'(\w+) posts big blind \(([0-9.]+)\)', line)
                if match:
                    actions.append({
                        'sequence': action_sequence,
                        'player': match.group(1),
                        'action': 'post_bb',
                        'amount': float(match.group(2)),
                        'total_bet': float(match.group(2)),
                        'street': current_street
                    })
                    action_sequence += 1
            elif ' folds' in line:
                player = line.split(' folds')[0].strip()
                actions.append({
                    'sequence': action_sequence,
                    'player': player,
                    'action': 'fold',
                    'amount': 0.0,
                    'total_bet': 0.0,
                    'street': current_street
                })
                action_sequence += 1
            elif ' calls' in line:
                match = re.search(r'(\w+) calls \(([0-9.]+)\)', line)
                if match:
                    actions.append({
                        'sequence': action_sequence,
                        'player': match.group(1),
                        'action': 'call',
                        'amount': float(match.group(2)),
                        'total_bet': float(match.group(2)),
                        'street': current_street
                    })
                    action_sequence += 1
            elif ' raises' in line:
                match = re.search(r'(\w+) raises ([0-9.]+) to ([0-9.]+)', line)
                if match:
                    actions.append({
                        'sequence': action_sequence,
                        'player': match.group(1),
                        'action': 'raise',
                        'amount': float(match.group(2)),
                        'total_bet': float(match.group(3)),
                        'street': current_street
                    })
                    action_sequence += 1
            elif ' bets' in line:
                match = re.search(r'(\w+) bets \(([0-9.]+)\)', line)
                if match:
                    actions.append({
                        'sequence': action_sequence,
                        'player': match.group(1),
                        'action': 'bet',
                        'amount': float(match.group(2)),
                        'total_bet': float(match.group(2)),
                        'street': current_street
                    })
                    action_sequence += 1
            elif ' checks' in line:
                player = line.split(' checks')[0].strip()
                actions.append({
                    'sequence': action_sequence,
                    'player': player,
                    'action': 'check',
                    'amount': 0.0,
                    'total_bet': 0.0,
                    'street': current_street
                })
                action_sequence += 1

        return actions

    def _parse_summary(self, lines: List[str]) -> Dict:
        """Parse summary section for pot, rake, board cards, and player ending balances."""
        summary = {'pot_size': 0.0, 'rake': 0.0, 'board_cards': '', 'player_balances': {}}

        for line in lines:
            if line.startswith('Main Pot:'):
                pot_match = re.search(r'Main Pot: \$([0-9.]+)', line)
                rake_match = re.search(r'Rake: \$([0-9.]+)', line)
                if pot_match:
                    summary['pot_size'] = float(pot_match.group(1))
                if rake_match:
                    summary['rake'] = float(rake_match.group(1))

            elif line.startswith('Board:'):
                board_match = re.search(r'Board: \[ ([^\]]+) \]', line)
                if board_match:
                    cards = board_match.group(1).replace(' ', '').split(',')
                    summary['board_cards'] = ','.join(cards)

            elif ' balance $' in line:
                # Parse player ending balances: "Player1 balance $6.46, lost $0.02 (folded)"
                balance_match = re.search(r'(\w+) balance \$([0-9.]+)', line)
                if balance_match:
                    player_name = balance_match.group(1)
                    ending_balance = float(balance_match.group(2))
                    summary['player_balances'][player_name] = ending_balance

                    # Also extract net result if present
                    net_match = re.search(r'net ([+-]\$[0-9.]+)', line)
                    if net_match:
                        net_str = net_match.group(1).replace('$', '')
                        summary['player_balances'][f'{player_name}_net'] = float(net_str)
                    elif 'lost $' in line:
                        lost_match = re.search(r'lost \$([0-9.]+)', line)
                        if lost_match:
                            summary['player_balances'][f'{player_name}_net'] = -float(lost_match.group(1))
                    elif "didn't bet" in line:
                        summary['player_balances'][f'{player_name}_net'] = 0.0

        return summary


class DatabaseImporter:
    def __init__(self, connection_string: str):
        self.connection_string = connection_string
        self.logger = logging.getLogger(__name__)

    def import_hands(self, hands: List[HandData]) -> tuple[bool, int, int]:
        """Import list of hands into the database. Returns (success, new_hands, skipped_hands)."""
        try:
            new_hands = 0
            skipped_hands = 0

            with psycopg2.connect(self.connection_string) as conn:
                with conn.cursor() as cur:
                    for hand in hands:
                        if self._insert_hand(cur, hand):
                            new_hands += 1
                        else:
                            skipped_hands += 1
                    conn.commit()

            self.logger.info(f"Import complete: {new_hands} new hands, {skipped_hands} duplicates skipped")
            return True, new_hands, skipped_hands

        except Exception as e:
            self.logger.error(f"Database import error: {e}")
            return False, 0, 0

    def _insert_hand(self, cursor, hand: HandData) -> bool:
        """Insert a single hand and its related data. Returns True if hand was inserted, False if skipped (duplicate)."""
        # Check if hand already exists
        cursor.execute("SELECT 1 FROM hands WHERE hand_id = %s", (hand.hand_id,))
        if cursor.fetchone():
            return False  # Hand already exists, skip

        # Insert main hand record
        cursor.execute("""
            INSERT INTO hands (hand_id, game_timestamp, small_blind, big_blind,
                             table_name, button_seat, total_players, max_players,
                             pot_size, rake, board_cards)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            hand.hand_id, hand.game_timestamp, hand.small_blind, hand.big_blind,
            hand.table_name, hand.button_seat, hand.total_players, hand.max_players,
            hand.pot_size, hand.rake, hand.board_cards
        ))

        # Insert players
        for player in hand.players:
            cursor.execute("""
                INSERT INTO hand_players (hand_id, seat_number, player_name,
                                        starting_stack, ending_stack, net_result,
                                        hole_cards, final_hand, participated, folded)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                hand.hand_id, player['seat'], player['name'],
                player['starting_stack'], player['ending_stack'], player['net_result'],
                player['hole_cards'], player['final_hand'],
                player['participated'], player['folded']
            ))

        # Insert actions
        for action in hand.actions:
            cursor.execute("""
                INSERT INTO hand_actions (hand_id, action_sequence, player_name,
                                        action_type, amount, total_bet, street)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (
                hand.hand_id, action['sequence'], action['player'],
                action['action'], action['amount'], action['total_bet'], action['street']
            ))

        return True  # Hand was successfully inserted


class PokerImporterGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Poker Hand History Importer")
        self.root.geometry("800x700")

        # Queue for thread communication
        self.queue = Queue()

        # Setup logging to capture to GUI
        self.setup_logging()

        self.create_widgets()

        # Start checking for log messages
        self.check_queue()

    def setup_logging(self):
        """Setup logging to capture messages for GUI display."""
        self.log_handler = QueueHandler(self.queue)
        self.log_handler.setLevel(logging.INFO)
        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        self.log_handler.setFormatter(formatter)

        # Add handler to root logger
        logging.getLogger().addHandler(self.log_handler)
        logging.getLogger().setLevel(logging.INFO)

    def create_widgets(self):
        """Create all GUI widgets."""
        # Main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # File/Directory selection frame
        file_frame = ttk.LabelFrame(main_frame, text="Source Selection", padding="10")
        file_frame.grid(row=0, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=5)

        # Radio buttons for selection type
        self.selection_type = tk.StringVar(value="directory")
        ttk.Radiobutton(file_frame, text="Import Directory", variable=self.selection_type,
                       value="directory", command=self.on_selection_type_change).grid(row=0, column=0, sticky=tk.W)
        ttk.Radiobutton(file_frame, text="Import Single File", variable=self.selection_type,
                       value="file", command=self.on_selection_type_change).grid(row=0, column=1, sticky=tk.W, padx=(20,0))
        ttk.Radiobutton(file_frame, text="Import Multiple Files", variable=self.selection_type,
                       value="multiple_files", command=self.on_selection_type_change).grid(row=0, column=2, sticky=tk.W, padx=(20,0))

        # Path selection
        self.path_label = ttk.Label(file_frame, text="Directory:")
        self.path_label.grid(row=1, column=0, sticky=tk.W, pady=5)
        self.path_var = tk.StringVar()
        self.path_entry = ttk.Entry(file_frame, textvariable=self.path_var, width=60)
        self.path_entry.grid(row=1, column=1, padx=5)
        self.browse_button = ttk.Button(file_frame, text="Browse", command=self.browse_path)
        self.browse_button.grid(row=1, column=2)

        # Multiple files selection (initially hidden)
        self.files_label = ttk.Label(file_frame, text="Selected Files:")
        self.files_listbox = tk.Listbox(file_frame, height=4, width=70)
        self.files_scrollbar = ttk.Scrollbar(file_frame, orient="vertical", command=self.files_listbox.yview)
        self.files_listbox.configure(yscrollcommand=self.files_scrollbar.set)

        # Control buttons for multiple files
        self.files_button_frame = ttk.Frame(file_frame)
        self.clear_files_button = ttk.Button(self.files_button_frame, text="Clear All", command=self.clear_selected_files)
        self.clear_files_button.pack(side="left", padx=5)
        self.remove_file_button = ttk.Button(self.files_button_frame, text="Remove Selected", command=self.remove_selected_file)
        self.remove_file_button.pack(side="left", padx=5)

        # Storage for selected files
        self.selected_files = []

        # Initialize with directory mode (default)
        self.show_single_path_selection()

        # Database connection frame
        db_frame = ttk.LabelFrame(main_frame, text="Database Connection", padding="10")
        db_frame.grid(row=1, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=10)

        # Database fields
        ttk.Label(db_frame, text="Host:").grid(row=0, column=0, sticky=tk.W)
        self.host_var = tk.StringVar(value="localhost")
        ttk.Entry(db_frame, textvariable=self.host_var, width=20).grid(row=0, column=1, padx=5)

        ttk.Label(db_frame, text="Port:").grid(row=0, column=2, sticky=tk.W, padx=(20,0))
        self.port_var = tk.StringVar(value="5432")
        ttk.Entry(db_frame, textvariable=self.port_var, width=10).grid(row=0, column=3, padx=5)

        ttk.Label(db_frame, text="Database:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.db_name_var = tk.StringVar(value="postgres")
        ttk.Entry(db_frame, textvariable=self.db_name_var, width=20).grid(row=1, column=1, padx=5)

        ttk.Label(db_frame, text="User:").grid(row=1, column=2, sticky=tk.W, padx=(20,0))
        self.user_var = tk.StringVar(value="postgres")
        ttk.Entry(db_frame, textvariable=self.user_var, width=20).grid(row=1, column=3, padx=5)

        ttk.Label(db_frame, text="Password:").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.password_var = tk.StringVar()
        ttk.Entry(db_frame, textvariable=self.password_var, width=20, show="*").grid(row=2, column=1, padx=5)

        # Control buttons
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=2, column=0, columnspan=3, pady=20)

        self.import_button = ttk.Button(button_frame, text="Start Import", command=self.start_import)
        self.import_button.pack(side=tk.LEFT, padx=5)

        ttk.Button(button_frame, text="Test Connection", command=self.test_connection).pack(side=tk.LEFT, padx=5)

        # Progress bar
        ttk.Label(main_frame, text="Progress:").grid(row=3, column=0, sticky=tk.W, pady=5)
        self.progress_var = tk.StringVar(value="Ready")
        ttk.Label(main_frame, textvariable=self.progress_var).grid(row=3, column=1, sticky=tk.W)

        self.progress_bar = ttk.Progressbar(main_frame, mode='indeterminate')
        self.progress_bar.grid(row=4, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=5)

        # Log display
        ttk.Label(main_frame, text="Log:").grid(row=5, column=0, sticky=tk.W, pady=(20,5))
        self.log_text = scrolledtext.ScrolledText(main_frame, height=20, width=80)
        self.log_text.grid(row=6, column=0, columnspan=3, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)

        # Configure grid weights
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        main_frame.grid_rowconfigure(6, weight=1)
        main_frame.grid_columnconfigure(1, weight=1)

    def on_selection_type_change(self):
        """Handle radio button change."""
        selection_type = self.selection_type.get()

        if selection_type == "directory":
            self.path_label.config(text="Directory:")
            self.show_single_path_selection()
        elif selection_type == "file":
            self.path_label.config(text="File:")
            self.show_single_path_selection()
        elif selection_type == "multiple_files":
            self.path_label.config(text="Files:")
            self.show_multiple_files_selection()

    def show_single_path_selection(self):
        """Show single path entry and hide multiple files widgets."""
        self.path_entry.grid()

        # Hide multiple files widgets
        self.files_label.grid_remove()
        self.files_listbox.grid_remove()
        self.files_scrollbar.grid_remove()
        self.files_button_frame.grid_remove()

    def show_multiple_files_selection(self):
        """Show multiple files widgets and hide single path entry."""
        self.path_entry.grid_remove()

        # Show multiple files widgets
        self.files_label.grid(row=2, column=0, sticky=tk.W, pady=(10,5))
        self.files_listbox.grid(row=2, column=1, padx=5, pady=(10,5), sticky=(tk.W, tk.E))
        self.files_scrollbar.grid(row=2, column=2, sticky=(tk.N, tk.S), pady=(10,5))
        self.files_button_frame.grid(row=3, column=1, sticky=tk.W, pady=(0,5))

        # Update the display
        self.update_files_display()

    def browse_path(self):
        """Open file or directory browser dialog based on selection type."""
        selection_type = self.selection_type.get()

        if selection_type == "directory":
            path = filedialog.askdirectory()
            if path:
                self.path_var.set(path)

        elif selection_type == "file":
            path = filedialog.askopenfilename(
                title="Select Poker Hand History File",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
            )
            if path:
                self.path_var.set(path)

        elif selection_type == "multiple_files":
            files = filedialog.askopenfilenames(
                title="Select Multiple Poker Hand History Files",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
            )
            if files:
                # Add new files to the list (avoid duplicates)
                for file_path in files:
                    if file_path not in self.selected_files:
                        self.selected_files.append(file_path)
                self.update_files_display()

    def update_files_display(self):
        """Update the files listbox display."""
        self.files_listbox.delete(0, tk.END)
        for file_path in self.selected_files:
            filename = os.path.basename(file_path)
            self.files_listbox.insert(tk.END, filename)

    def clear_selected_files(self):
        """Clear all selected files."""
        self.selected_files.clear()
        self.update_files_display()

    def remove_selected_file(self):
        """Remove the selected file from the list."""
        selection = self.files_listbox.curselection()
        if selection:
            index = selection[0]
            del self.selected_files[index]
            self.update_files_display()

    def test_connection(self):
        """Test database connection."""
        try:
            conn_string = self.get_connection_string()
            with psycopg2.connect(conn_string) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT version();")
                    version = cur.fetchone()[0]

            messagebox.showinfo("Success", f"Connection successful!\n\nPostgreSQL version:\n{version}")

        except Exception as e:
            messagebox.showerror("Connection Error", f"Failed to connect to database:\n\n{str(e)}")

    def get_connection_string(self):
        """Build connection string from GUI fields."""
        return (f"host={self.host_var.get()} port={self.port_var.get()} "
                f"dbname={self.db_name_var.get()} user={self.user_var.get()} "
                f"password={self.password_var.get()}")

    def validate_inputs(self):
        """Validate all required inputs."""
        selection_type = self.selection_type.get()

        if selection_type == "multiple_files":
            # Validate multiple files selection
            if not self.selected_files:
                messagebox.showerror("Error", "Please select one or more poker files.")
                return False

            # Check each selected file
            for file_path in self.selected_files:
                if not os.path.exists(file_path):
                    messagebox.showerror("Error", f"File does not exist: {os.path.basename(file_path)}")
                    return False
                if not file_path.endswith('.txt'):
                    messagebox.showerror("Error", f"Please select only .txt files: {os.path.basename(file_path)}")
                    return False

        else:
            # Validate single path selection (directory or single file)
            if not self.path_var.get():
                selection_type_name = "file" if selection_type == "file" else "directory"
                messagebox.showerror("Error", f"Please select a {selection_type_name} containing poker data.")
                return False

            if not os.path.exists(self.path_var.get()):
                selection_type_name = "file" if selection_type == "file" else "directory"
                messagebox.showerror("Error", f"Selected {selection_type_name} does not exist.")
                return False

            # Additional validation for single file type
            if selection_type == "file" and not self.path_var.get().endswith('.txt'):
                messagebox.showerror("Error", "Please select a .txt file.")
                return False

        required_fields = [
            (self.db_name_var.get(), "Database name"),
            (self.user_var.get(), "Database user"),
            (self.password_var.get(), "Database password")
        ]

        for value, field_name in required_fields:
            if not value.strip():
                messagebox.showerror("Error", f"{field_name} is required.")
                return False

        return True

    def start_import(self):
        """Start the import process in a separate thread."""
        if not self.validate_inputs():
            return

        # Disable import button
        self.import_button.config(state='disabled')
        self.progress_bar.start()
        self.progress_var.set("Starting import...")

        # Clear log
        self.log_text.delete(1.0, tk.END)

        # Start import in thread
        thread = threading.Thread(target=self.import_worker, daemon=True)
        thread.start()

    def import_worker(self):
        """Worker function for import process."""
        try:
            conn_string = self.get_connection_string()
            parser_obj = PokerHandParser()
            importer = DatabaseImporter(conn_string)

            path = self.path_var.get()
            total_new_hands = 0
            total_skipped_hands = 0
            processed_files = 0

            # Determine processing mode
            selection_type = self.selection_type.get()

            if selection_type == "file":
                # Process single file
                file_path = path
                filename = os.path.basename(file_path)

                self.queue.put(('progress', f"Processing {filename}..."))

                hands = parser_obj.parse_file(file_path)
                if hands:
                    success, new_hands, skipped_hands = importer.import_hands(hands)
                    if success:
                        total_new_hands += new_hands
                        total_skipped_hands += skipped_hands
                        processed_files = 1
                        if skipped_hands > 0:
                            self.queue.put(('log', f"✓ {filename}: {new_hands} new, {skipped_hands} duplicates skipped"))
                        else:
                            self.queue.put(('log', f"✓ Imported {new_hands} hands from {filename}"))
                    else:
                        self.queue.put(('log', f"✗ Failed to import hands from {filename}"))
                else:
                    self.queue.put(('log', f"⚠ No hands found in {filename}"))

            elif selection_type == "multiple_files":
                # Process multiple selected files
                selected_files = self.selected_files

                if not selected_files:
                    self.queue.put(('error', "No files selected for import"))
                    return

                for file_path in selected_files:
                    filename = os.path.basename(file_path)

                    self.queue.put(('progress', f"Processing {filename}..."))

                    hands = parser_obj.parse_file(file_path)
                    if hands:
                        success, new_hands, skipped_hands = importer.import_hands(hands)
                        if success:
                            total_new_hands += new_hands
                            total_skipped_hands += skipped_hands
                            processed_files += 1
                            if skipped_hands > 0:
                                self.queue.put(('log', f"✓ {filename}: {new_hands} new, {skipped_hands} duplicates skipped"))
                            else:
                                self.queue.put(('log', f"✓ Imported {new_hands} hands from {filename}"))
                        else:
                            self.queue.put(('log', f"✗ Failed to import hands from {filename}"))
                    else:
                        self.queue.put(('log', f"⚠ No hands found in {filename}"))

            else:
                # Process directory
                directory = path
                # Get list of .txt files
                txt_files = [f for f in os.listdir(directory) if f.endswith('.txt')]

                if not txt_files:
                    self.queue.put(('error', f"No .txt files found in directory: {directory}"))
                    return

                for filename in txt_files:
                    file_path = os.path.join(directory, filename)

                    self.queue.put(('progress', f"Processing {filename}..."))

                    hands = parser_obj.parse_file(file_path)
                    if hands:
                        success, new_hands, skipped_hands = importer.import_hands(hands)
                        if success:
                            total_new_hands += new_hands
                            total_skipped_hands += skipped_hands
                            processed_files += 1
                            if skipped_hands > 0:
                                self.queue.put(('log', f"✓ {filename}: {new_hands} new, {skipped_hands} duplicates skipped"))
                            else:
                                self.queue.put(('log', f"✓ Imported {new_hands} hands from {filename}"))
                        else:
                            self.queue.put(('log', f"✗ Failed to import hands from {filename}"))
                    else:
                        self.queue.put(('log', f"⚠ No hands found in {filename}"))

            # Success message
            if selection_type == "file":
                if total_skipped_hands > 0:
                    self.queue.put(('complete', f"Import complete! {total_new_hands} new hands, {total_skipped_hands} duplicates skipped."))
                else:
                    self.queue.put(('complete', f"Import complete! Imported {total_new_hands} hands from file."))
            elif selection_type == "multiple_files":
                if total_skipped_hands > 0:
                    self.queue.put(('complete', f"Import complete! Processed {processed_files} files, {total_new_hands} new hands, {total_skipped_hands} duplicates skipped."))
                else:
                    self.queue.put(('complete', f"Import complete! Processed {processed_files} files, {total_new_hands} total hands."))
            else:  # directory
                if total_skipped_hands > 0:
                    self.queue.put(('complete', f"Import complete! Processed {processed_files} files, {total_new_hands} new hands, {total_skipped_hands} duplicates skipped."))
                else:
                    self.queue.put(('complete', f"Import complete! Processed {processed_files} files, {total_new_hands} total hands."))

        except Exception as e:
            self.queue.put(('error', f"Import failed: {str(e)}"))

    def check_queue(self):
        """Check for messages from worker thread."""
        try:
            while True:
                msg_type, message = self.queue.get_nowait()

                if msg_type == 'log':
                    self.log_text.insert(tk.END, f"{datetime.now().strftime('%H:%M:%S')} - {message}\n")
                    self.log_text.see(tk.END)

                elif msg_type == 'progress':
                    self.progress_var.set(message)

                elif msg_type == 'complete':
                    self.progress_bar.stop()
                    self.progress_var.set("Complete")
                    self.import_button.config(state='normal')
                    self.log_text.insert(tk.END, f"{datetime.now().strftime('%H:%M:%S')} - {message}\n")
                    self.log_text.see(tk.END)
                    messagebox.showinfo("Success", message)

                elif msg_type == 'error':
                    self.progress_bar.stop()
                    self.progress_var.set("Error")
                    self.import_button.config(state='normal')
                    self.log_text.insert(tk.END, f"{datetime.now().strftime('%H:%M:%S')} - ERROR: {message}\n")
                    self.log_text.see(tk.END)
                    messagebox.showerror("Error", message)

        except:
            pass  # Queue is empty

        # Schedule next check
        self.root.after(100, self.check_queue)


class QueueHandler(logging.Handler):
    """Custom logging handler that puts messages in a queue."""
    def __init__(self, queue):
        super().__init__()
        self.queue = queue

    def emit(self, record):
        self.queue.put(('log', self.format(record)))


def main():
    """Main function to start the GUI."""
    root = tk.Tk()
    app = PokerImporterGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()