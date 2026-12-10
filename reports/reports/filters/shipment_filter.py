import datetime
from django.utils import timezone

class ShipmentFilter:
    @staticmethod
    def get_date_range(duration, from_date_str: str = None, to_date_str: str = None):
        """
        Calculates the start and end dates based on duration filter.
        Handles int (1-7), string presets ("this month", "last month", etc.), or None/all/0.
        """
        today = timezone.localdate()

        if isinstance(from_date_str, str) and from_date_str.lower() in ("null", "undefined", "none", ""):
            from_date_str = None
        if isinstance(to_date_str, str) and to_date_str.lower() in ("null", "undefined", "none", ""):
            to_date_str = None

        if duration is None or str(duration).strip().lower() in ("all", "0", "none", "null", "undefined", "nan", "select", ""):
            if from_date_str or to_date_str:
                duration_str = "7"
            else:
                return None, None
        else:
            duration_str = str(duration).strip().lower()

        if duration_str in ("1", "this month", "this_month"):
            start_date = today.replace(day=1)
            end_date = today
            return start_date, end_date
        elif duration_str in ("2", "last month", "last_month"):
            first_day_this_month = today.replace(day=1)
            last_day_last_month = first_day_this_month - datetime.timedelta(days=1)
            start_date = last_day_last_month.replace(day=1)
            end_date = last_day_last_month
            return start_date, end_date
        elif duration_str in ("3", "last 3 months", "last_3_months"):
            months_back = 3
            year = today.year
            month = today.month - months_back
            while month <= 0:
                month += 12
                year -= 1
            start_date = datetime.date(year, month, 1)
            end_date = today
            return start_date, end_date
        elif duration_str in ("4", "last 6 months", "last_6_months"):
            months_back = 6
            year = today.year
            month = today.month - months_back
            while month <= 0:
                month += 12
                year -= 1
            start_date = datetime.date(year, month, 1)
            end_date = today
            return start_date, end_date
        elif duration_str in ("5", "last 9 months", "last_9_months"):
            months_back = 9
            year = today.year
            month = today.month - months_back
            while month <= 0:
                month += 12
                year -= 1
            start_date = datetime.date(year, month, 1)
            end_date = today
            return start_date, end_date
        elif duration_str in ("6", "last 1 year", "last 12 months", "last_1_year", "last_12_months"):
            months_back = 12
            year = today.year
            month = today.month - months_back
            while month <= 0:
                month += 12
                year -= 1
            start_date = datetime.date(year, month, 1)
            end_date = today
            return start_date, end_date
        elif duration_str in ("7", "custom date", "custom_date", "custom"):
            if not from_date_str and not to_date_str:
                return None, None
            if not from_date_str or not to_date_str:
                raise ValueError("Both start_date/from_date and end_date/to_date must be provided for custom date range.")
            try:
                if isinstance(from_date_str, datetime.date):
                    start_date = from_date_str
                else:
                    start_date = datetime.datetime.strptime(str(from_date_str)[:10], "%Y-%m-%d").date()

                if isinstance(to_date_str, datetime.date):
                    end_date = to_date_str
                else:
                    end_date = datetime.datetime.strptime(str(to_date_str)[:10], "%Y-%m-%d").date()
            except ValueError:
                raise ValueError("from_date and to_date must be in YYYY-MM-DD format.")
            
            if start_date > end_date:
                raise ValueError("from_date cannot be greater than to_date.")
            return start_date, end_date
        else:
            return None, None
