from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from datetime import date, timedelta
from backend.app.models.models import EventCalendar

class EventService:
    @staticmethod
    def get_active_event(db: Session, category: str, target_date: date) -> EventCalendar:
        """
        Retrieves the highest priority active event for a given category and date.
        Checks both global events (category=None) and category-specific events.
        """
        event = db.query(EventCalendar).filter(
            and_(
                EventCalendar.start_date <= target_date,
                EventCalendar.end_date >= target_date,
                or_(
                    EventCalendar.category == category,
                    EventCalendar.category == None,
                    EventCalendar.category == ""
                )
            )
        ).order_by(EventCalendar.priority.desc(), EventCalendar.event_id.desc()).first()
        return event

    @staticmethod
    def get_active_event_multiplier(db: Session, category: str, target_date: date) -> float:
        """
        Helper that returns the expected demand multiplier for the active event, or 1.0.
        """
        event = EventService.get_active_event(db, category, target_date)
        return event.expected_demand_multiplier if event else 1.0

    @staticmethod
    def get_upcoming_events(db: Session, category: str, current_date: date, lookahead_days: int = 30) -> list:
        """
        Retrieves all upcoming events within the lookahead window (current_date to current_date + lookahead_days)
        that match either the given category or are global events.
        """
        end_lookahead = current_date + timedelta(days=lookahead_days)
        events = db.query(EventCalendar).filter(
            and_(
                EventCalendar.start_date >= current_date,
                EventCalendar.start_date <= end_lookahead,
                or_(
                    EventCalendar.category == category,
                    EventCalendar.category == None,
                    EventCalendar.category == ""
                )
            )
        ).order_by(EventCalendar.start_date.asc(), EventCalendar.priority.desc()).all()
        return events
