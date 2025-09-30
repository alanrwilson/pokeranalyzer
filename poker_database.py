#!/usr/bin/env python3
"""
Database query classes for poker analysis GUI
"""

import psycopg2
import pandas as pd
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
import logging


class PokerDatabase:
    """Base database connection and query class."""

    def __init__(self, connection_string: str):
        self.connection_string = connection_string
        self.logger = logging.getLogger(__name__)

    def test_connection(self) -> Tuple[bool, str]:
        """Test database connection. Returns (success, message)."""
        try:
            with psycopg2.connect(self.connection_string) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM hands")
                    count = cur.fetchone()[0]
                    return True, f"Connected successfully. {count} hands in database."
        except Exception as e:
            return False, f"Connection failed: {str(e)}"

    def execute_query(self, query: str, params: tuple = ()) -> pd.DataFrame:
        """Execute a query and return results as pandas DataFrame."""
        try:
            with psycopg2.connect(self.connection_string) as conn:
                return pd.read_sql_query(query, conn, params=params)
        except Exception as e:
            self.logger.error(f"Query execution failed: {e}")
            return pd.DataFrame()


class PokerStatsQuery(PokerDatabase):
    """Queries for overall poker statistics."""

    def get_overall_stats(self, start_date: Optional[datetime] = None,
                         end_date: Optional[datetime] = None) -> Dict:
        """Get overall poker statistics."""

        date_filter = ""
        params = []

        if start_date and end_date:
            date_filter = "AND h.game_timestamp BETWEEN %s AND %s"
            params = [start_date, end_date]

        query = f"""
        SELECT
            COUNT(DISTINCT h.hand_id) as total_hands,
            COUNT(DISTINCT CASE WHEN hp.player_name = 'Hero' THEN h.hand_id END) as hero_hands,
            ROUND(SUM(CASE WHEN hp.player_name = 'Hero' THEN hp.net_result ELSE 0 END), 2) as total_profit,
            ROUND(AVG(CASE WHEN hp.player_name = 'Hero' THEN hp.net_result ELSE NULL END), 2) as avg_profit_per_hand,
            ROUND(AVG(h.pot_size), 2) as avg_pot_size,
            COUNT(DISTINCT h.table_name) as tables_played,
            MIN(h.game_timestamp) as first_hand,
            MAX(h.game_timestamp) as last_hand
        FROM hands h
        LEFT JOIN hand_players hp ON h.hand_id = hp.hand_id
        WHERE 1=1 {date_filter}
        """

        df = self.execute_query(query, tuple(params))
        if df.empty:
            return {}

        row = df.iloc[0]
        return {
            'total_hands': int(row.get('total_hands', 0)),
            'hero_hands': int(row.get('hero_hands', 0)),
            'total_profit': float(row.get('total_profit', 0)),
            'avg_profit_per_hand': float(row.get('avg_profit_per_hand', 0)),
            'avg_pot_size': float(row.get('avg_pot_size', 0)),
            'tables_played': int(row.get('tables_played', 0)),
            'first_hand': row.get('first_hand'),
            'last_hand': row.get('last_hand')
        }

    def get_street_statistics(self) -> pd.DataFrame:
        """Get statistics by street where Hero acted."""
        query = """
        WITH hero_actions AS (
            SELECT
                h.hand_id,
                hp.net_result,
                ha.street,
                ha.action_type,
                ROW_NUMBER() OVER (PARTITION BY h.hand_id ORDER BY ha.action_sequence DESC) as last_action
            FROM hands h
            JOIN hand_players hp ON h.hand_id = hp.hand_id
            JOIN hand_actions ha ON h.hand_id = ha.hand_id
            WHERE hp.player_name = 'Hero' AND ha.player_name = 'Hero'
        )
        SELECT
            street,
            COUNT(*) as hands,
            COUNT(CASE WHEN net_result > 0 THEN 1 END) as wins,
            COUNT(CASE WHEN net_result < 0 THEN 1 END) as losses,
            ROUND(SUM(net_result), 2) as total_result,
            ROUND(AVG(net_result), 2) as avg_result
        FROM hero_actions
        WHERE last_action = 1
        GROUP BY street
        ORDER BY
            CASE street
                WHEN 'preflop' THEN 1
                WHEN 'flop' THEN 2
                WHEN 'turn' THEN 3
                WHEN 'river' THEN 4
                ELSE 5
            END
        """
        return self.execute_query(query)


class HeroAnalysisQuery(PokerDatabase):
    """Queries for Hero-specific analysis."""

    def get_hero_summary(self) -> Dict:
        """Get Hero's overall performance summary."""
        query = """
        SELECT
            COUNT(*) as total_hands,
            COUNT(CASE WHEN hero_net_result > 0 THEN 1 END) as winning_hands,
            COUNT(CASE WHEN hero_net_result < 0 THEN 1 END) as losing_hands,
            COUNT(CASE WHEN hero_net_result = 0 THEN 1 END) as break_even_hands,
            ROUND(SUM(hero_net_result), 2) as total_profit,
            ROUND(AVG(hero_net_result), 2) as avg_profit_per_hand,
            ROUND(100.0 * COUNT(CASE WHEN hero_net_result > 0 THEN 1 END) / COUNT(*), 1) as win_rate,
            MAX(hero_net_result) as biggest_win,
            MIN(hero_net_result) as biggest_loss
        FROM hero_hands
        """

        df = self.execute_query(query)
        if df.empty:
            return {}

        row = df.iloc[0]
        return {
            'total_hands': int(row.get('total_hands', 0)),
            'winning_hands': int(row.get('winning_hands', 0)),
            'losing_hands': int(row.get('losing_hands', 0)),
            'break_even_hands': int(row.get('break_even_hands', 0)),
            'total_profit': float(row.get('total_profit', 0)),
            'avg_profit_per_hand': float(row.get('avg_profit_per_hand', 0)),
            'win_rate': float(row.get('win_rate', 0)),
            'biggest_win': float(row.get('biggest_win', 0)),
            'biggest_loss': float(row.get('biggest_loss', 0))
        }

    def get_starting_hands_performance(self, limit: int = 20) -> pd.DataFrame:
        """Get performance by starting hand."""
        query = f"""
        SELECT
            hole_cards,
            COUNT(*) as hands_played,
            COUNT(CASE WHEN hero_net_result > 0 THEN 1 END) as wins,
            ROUND(SUM(hero_net_result), 2) as total_profit,
            ROUND(AVG(hero_net_result), 2) as avg_profit,
            ROUND(100.0 * COUNT(CASE WHEN hero_net_result > 0 THEN 1 END) / COUNT(*), 1) as win_rate
        FROM hero_hands
        WHERE hole_cards IS NOT NULL AND hole_cards != ''
        GROUP BY hole_cards
        HAVING COUNT(*) >= 3
        ORDER BY total_profit DESC
        LIMIT {limit}
        """
        return self.execute_query(query)

    def get_profit_over_time(self, period: str = 'day') -> pd.DataFrame:
        """Get cumulative profit over time."""
        if period == 'day':
            date_trunc = 'day'
        elif period == 'week':
            date_trunc = 'week'
        elif period == 'month':
            date_trunc = 'month'
        else:
            date_trunc = 'day'

        query = f"""
        SELECT
            DATE_TRUNC('{date_trunc}', game_timestamp) as period,
            COUNT(*) as hands,
            ROUND(SUM(hero_net_result), 2) as profit,
            ROUND(SUM(SUM(hero_net_result)) OVER (ORDER BY DATE_TRUNC('{date_trunc}', game_timestamp)), 2) as cumulative_profit
        FROM hero_hands
        GROUP BY DATE_TRUNC('{date_trunc}', game_timestamp)
        ORDER BY period
        """
        return self.execute_query(query)

    def get_action_patterns_by_street(self) -> pd.DataFrame:
        """Get Hero's action patterns by street with win/loss breakdown."""
        query = """
        WITH hero_street_actions AS (
            SELECT
                h.hand_id,
                ha.street,
                ha.action_type,
                hp.net_result,
                CASE
                    WHEN hp.net_result > 0 THEN 'Win'
                    WHEN hp.net_result < 0 THEN 'Loss'
                    ELSE 'Push'
                END as result_category
            FROM hands h
            JOIN hand_players hp ON h.hand_id = hp.hand_id
            JOIN hand_actions ha ON h.hand_id = ha.hand_id AND ha.player_name = 'Hero'
            WHERE hp.player_name = 'Hero'
        )
        SELECT
            street,
            action_type,
            result_category,
            COUNT(*) as action_count,
            ROUND(AVG(net_result), 2) as avg_result,
            ROUND(SUM(net_result), 2) as total_result
        FROM hero_street_actions
        GROUP BY street, action_type, result_category
        ORDER BY
            CASE street
                WHEN 'preflop' THEN 1
                WHEN 'flop' THEN 2
                WHEN 'turn' THEN 3
                WHEN 'river' THEN 4
                ELSE 5
            END,
            action_type,
            result_category
        """
        return self.execute_query(query)


class HandBrowserQuery(PokerDatabase):
    """Queries for browsing individual hands."""

    def get_hands_list(self, limit: int = 100, offset: int = 0,
                       filters: Optional[Dict] = None) -> pd.DataFrame:
        """Get a list of hands with basic information."""

        where_conditions = ["hp.player_name = 'Hero'"]
        params = []

        if filters:
            if filters.get('start_date'):
                where_conditions.append("h.game_timestamp >= %s")
                params.append(filters['start_date'])

            if filters.get('end_date'):
                where_conditions.append("h.game_timestamp <= %s")
                params.append(filters['end_date'])

            if filters.get('min_result'):
                where_conditions.append("hp.net_result >= %s")
                params.append(filters['min_result'])

            if filters.get('max_result'):
                where_conditions.append("hp.net_result <= %s")
                params.append(filters['max_result'])

        where_clause = " AND ".join(where_conditions)

        query = f"""
        SELECT
            h.hand_id,
            h.game_timestamp,
            h.table_name,
            hp.hole_cards,
            h.board_cards,
            hp.net_result,
            h.pot_size,
            h.total_players,
            CASE
                WHEN hp.net_result > 0 THEN 'WIN'
                WHEN hp.net_result < 0 THEN 'LOSS'
                ELSE 'PUSH'
            END as result_type
        FROM hands h
        JOIN hand_players hp ON h.hand_id = hp.hand_id
        WHERE {where_clause}
        ORDER BY h.game_timestamp DESC
        LIMIT {limit} OFFSET {offset}
        """

        return self.execute_query(query, tuple(params))

    def get_hand_details(self, hand_id: str) -> Dict:
        """Get detailed information for a specific hand."""

        # Get basic hand info
        hand_query = """
        SELECT * FROM hands WHERE hand_id = %s
        """
        hand_df = self.execute_query(hand_query, (hand_id,))

        # Get players info
        players_query = """
        SELECT * FROM hand_players WHERE hand_id = %s ORDER BY seat_number
        """
        players_df = self.execute_query(players_query, (hand_id,))

        # Get actions
        actions_query = """
        SELECT * FROM hand_actions WHERE hand_id = %s ORDER BY action_sequence
        """
        actions_df = self.execute_query(actions_query, (hand_id,))

        return {
            'hand_info': hand_df.to_dict('records')[0] if not hand_df.empty else {},
            'players': players_df.to_dict('records'),
            'actions': actions_df.to_dict('records')
        }


class RiverAnalysisQuery(PokerDatabase):
    """Queries for river hand analysis."""

    def get_river_summary(self) -> Dict:
        """Get summary of Hero's river performance."""
        query = """
        WITH river_hands AS (
            SELECT
                h.hand_id,
                hp.net_result,
                h.pot_size,
                NOT EXISTS (
                    SELECT 1 FROM hand_actions ha
                    WHERE ha.hand_id = h.hand_id
                    AND ha.player_name = 'Hero'
                    AND ha.action_type = 'fold'
                ) as went_to_showdown
            FROM hands h
            JOIN hand_players hp ON h.hand_id = hp.hand_id
            WHERE hp.player_name = 'Hero'
                AND LENGTH(h.board_cards) - LENGTH(REPLACE(h.board_cards, ',', '')) = 4
        )
        SELECT
            COUNT(*) as total_river_hands,
            COUNT(CASE WHEN went_to_showdown THEN 1 END) as showdown_hands,
            COUNT(CASE WHEN NOT went_to_showdown THEN 1 END) as folded_hands,
            COUNT(CASE WHEN went_to_showdown AND net_result > 0 THEN 1 END) as showdown_wins,
            COUNT(CASE WHEN went_to_showdown AND net_result < 0 THEN 1 END) as showdown_losses,
            ROUND(SUM(CASE WHEN went_to_showdown THEN net_result ELSE 0 END), 2) as showdown_profit,
            ROUND(SUM(CASE WHEN NOT went_to_showdown THEN net_result ELSE 0 END), 2) as fold_losses
        FROM river_hands
        """

        df = self.execute_query(query)
        if df.empty:
            return {}

        row = df.iloc[0]
        return {
            'total_river_hands': int(row.get('total_river_hands', 0)),
            'showdown_hands': int(row.get('showdown_hands', 0)),
            'folded_hands': int(row.get('folded_hands', 0)),
            'showdown_wins': int(row.get('showdown_wins', 0)),
            'showdown_losses': int(row.get('showdown_losses', 0)),
            'showdown_profit': float(row.get('showdown_profit', 0)),
            'fold_losses': float(row.get('fold_losses', 0))
        }

    def get_river_hands(self, result_type: str = 'all') -> pd.DataFrame:
        """Get river hands data. result_type: 'all', 'wins', 'losses'"""

        result_filter = ""
        if result_type == 'wins':
            result_filter = "AND hp.net_result > 0"
        elif result_type == 'losses':
            result_filter = "AND hp.net_result < 0"

        query = f"""
        SELECT
            h.hand_id,
            h.game_timestamp,
            hp.hole_cards,
            h.board_cards,
            hp.net_result,
            h.pot_size,
            hp.final_hand,
            CASE
                WHEN hp.net_result > 0 THEN 'WIN'
                WHEN hp.net_result < 0 THEN 'LOSS'
                ELSE 'PUSH'
            END as result_type
        FROM hands h
        JOIN hand_players hp ON h.hand_id = hp.hand_id
        WHERE hp.player_name = 'Hero'
            AND LENGTH(h.board_cards) - LENGTH(REPLACE(h.board_cards, ',', '')) = 4
            AND NOT EXISTS (
                SELECT 1 FROM hand_actions ha
                WHERE ha.hand_id = h.hand_id
                AND ha.player_name = 'Hero'
                AND ha.action_type = 'fold'
            )
            {result_filter}
        ORDER BY h.game_timestamp DESC
        """

        return self.execute_query(query)