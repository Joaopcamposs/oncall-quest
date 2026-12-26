"""Consultas de restaurantes e cardápios."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MenuCategory, MenuItem, Restaurant
from app.schemas import MenuItemOut, MenuSectionOut


class RestaurantQueries:
    """Leituras usadas pelo app do cliente."""

    @staticmethod
    def list_all(session: Session) -> list[Restaurant]:
        """Restaurantes em ordem de nome."""
        return list(session.scalars(select(Restaurant).order_by(Restaurant.name)))

    @staticmethod
    def menu(session: Session, restaurant_id: int) -> list[MenuSectionOut]:
        """Cardápio separado por seção."""
        categories = session.scalars(
            select(MenuCategory)
            .where(MenuCategory.restaurant_id == restaurant_id)
            .order_by(MenuCategory.id)
        )
        sections = []
        for category in categories:
            items = session.scalars(
                select(MenuItem).where(MenuItem.category_id == category.id).order_by(MenuItem.id)
            )
            sections.append(
                MenuSectionOut(
                    name=category.name,
                    items=[MenuItemOut.model_validate(item) for item in items],
                )
            )
        return sections
