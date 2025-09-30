# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a comprehensive poker hand history analysis system that parses poker hand history text files, stores them in PostgreSQL, and provides a GUI for analyzing performance. The project consists of three main components:

1. **Poker Hand Importer** (`poker_importer.py`) - Parses poker hand history files and imports them into PostgreSQL
2. **Analysis Database Layer** (`poker_database.py`) - Query classes for retrieving statistics and hand data
3. **Analysis GUI** (`poker_analyzer.py`) - Tkinter-based interface for visualizing and exploring data

## Architecture

### Data Flow
1. Raw hand history text files → `poker_importer.py` (parser) → PostgreSQL database
2. PostgreSQL database → `poker_database.py` (query layer) → `poker_analyzer.py` (GUI) → User

### Core Components

**poker_importer.py**
- `PokerHandParser` class: Parses hand history text files with regex-based extraction
- `PokerDatabaseImporter` class: Handles PostgreSQL insertion with duplicate detection
- `ImporterGUI` class: Tkinter interface for importing files with progress tracking
- Hand history format: Parses specific poker site format with headers like `***** Hand History For Game [ID] *****`

**poker_database.py**
- `PokerDatabase`: Base database connection and query execution
- `PokerStatsQuery`: Overall statistics and street-by-street performance
- `HeroAnalysisQuery`: Hero-specific analysis (starting hands, profit tracking, biggest wins/losses)
- `HandBrowserQuery`: Searchable/filterable hand retrieval
- `RiverAnalysisQuery`: River decision analysis (showdown vs fold)

**poker_analyzer.py**
- `PokerAnalyzerGUI`: Main GUI with tabbed interface (Overview, Hero Analysis, Hand Browser, River Analysis)
- Uses threading with Queue for background data loading
- Optional matplotlib integration for profit visualization

**poker_widgets.py**
- `HandDetailWindow`: Pop-up window showing complete hand replay
- `FilterFrame`: Reusable date/result filtering controls
- `DataTable`: Enhanced Treeview with sorting and CSV export
- `ProgressDialog`: Loading indicators for long operations

### Database Schema

**Tables:**
- `hands` - Core hand information (blinds, pot, board cards, timestamps)
- `hand_players` - Player-specific data per hand (stacks, results, hole cards)
- `hand_actions` - Complete action sequence with street tracking

**Views:**
- `hero_hands` - Filtered view for Hero's hands only
- `hand_summaries` - Aggregated action counts per hand

**Key indexes:** On hand_id, player_name, game_timestamp, and street for query performance

## Development Commands

### Setup
```bash
# Install importer dependencies
pip install -r requirements.txt

# Install analyzer dependencies (includes pandas, matplotlib)
pip install -r requirements_analyzer.txt

# Create database tables
psql -d your_database -f poker_tables.sql
```

### Running the Applications

**Import hand histories:**
```bash
python poker_importer.py
# Or with command-line arguments:
python poker_importer.py /path/to/poker/files --db-name poker_db --db-user postgres --db-password mypass
```

**Run analyzer GUI:**
```bash
python poker_analyzer.py
# Or use the quick-start wrapper:
python run_analyzer.py
```

### Database Operations

**Connect to database:**
```bash
psql -d poker_db -U postgres
```

**Common queries for debugging:**
```sql
-- Check hand count
SELECT COUNT(*) FROM hands;

-- Check Hero hands
SELECT COUNT(*) FROM hero_hands;

-- View recent hands
SELECT hand_id, game_timestamp, pot_size FROM hands ORDER BY game_timestamp DESC LIMIT 10;
```

## Key Implementation Details

### Hand History Parsing
- Regex patterns extract hand IDs, timestamps, blinds, table info, player stacks, and actions
- Actions are parsed with street context (preflop, flop, turn, river)
- Board cards stored as comma-separated string (e.g., "8h,Jd,Kd")
- Hero's hole cards are extracted; other players' cards are only known at showdown

### Database Import Strategy
- Uses `ON CONFLICT (hand_id) DO NOTHING` to prevent duplicate imports
- Three-phase insert: hands → hand_players → hand_actions
- Transaction-based: entire hand import succeeds or fails atomically
- Import progress tracked via GUI with file/hand counts

### GUI Architecture
- Single-threaded GUI with background workers for database operations
- Queue-based communication between threads
- Data caching: queries load once per refresh, filters apply to cached data
- All database queries go through the `poker_database.py` layer (never raw SQL in GUI)

### Module Dependencies
- `poker_importer.py` is standalone (only depends on psycopg2)
- `poker_analyzer.py` imports both `poker_database` and `poker_widgets`
- `poker_database.py` and `poker_widgets.py` are independent of each other

## Common Development Patterns

### Adding a New Analysis Query
1. Add query method to appropriate class in `poker_database.py` (e.g., `HeroAnalysisQuery`)
2. Return results as pandas DataFrame for tabular data or Dict for summary stats
3. Add corresponding GUI tab/section in `poker_analyzer.py`
4. Use threading for queries that may take >1 second

### Adding a New Filter
1. Use `FilterFrame` class from `poker_widgets.py` for consistency
2. Apply filters to cached DataFrames rather than re-querying database
3. Update relevant DataTable displays after filtering

### Testing Database Queries
- Test queries directly in psql before adding to code
- Use small date ranges for initial testing
- Verify query performance with EXPLAIN ANALYZE
- Check that Hero filtering works correctly (player_name = 'Hero')

## Notes

- Hero is the player being tracked (identified by player_name = 'Hero' in database)
- Hand results are in dollars/chips, stored as DECIMAL(10,2)
- Timestamps are in local time zone from hand history files
- GUI requires Python 3.7+ (uses dataclasses)
- Matplotlib is optional; GUI will disable charts if not available