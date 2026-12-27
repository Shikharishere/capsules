from typing import Optional
import sqlalchemy as sa
import sqlalchemy.orm as so
from app import db, login
from datetime import datetime, timezone, date
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin


class User(UserMixin, db.Model):
    id: so.Mapped[int] = so.mapped_column(primary_key=True)
    username: so.Mapped[str] = so.mapped_column(sa.String(64), index=True,
                                                unique=True)
    email: so.Mapped[str] = so.mapped_column(sa.String(120), index=True,
                                             unique=True)
    password_hash: so.Mapped[Optional[str]] = so.mapped_column(sa.String(256))

    capsules: so.WriteOnlyMapped['Capsule'] = so.relationship(
            back_populates='owner')

    def __repr__(self):
        return '<User {}>'.format(self.username)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Capsule(db.Model):
    id: so.Mapped[int] = so.mapped_column(primary_key=True)
    name: so.Mapped[str] = so.mapped_column(sa.String(72), index=True)
    created_at: so.Mapped[datetime] = so.mapped_column(
            index=True, default=lambda: datetime.now(timezone.utc))
    expire: so.Mapped[date] = so.mapped_column(sa.Date, index=True)
    user_id: so.Mapped[int] = so.mapped_column(sa.ForeignKey(User.id),
                                               index=True)
    owner: so.Mapped[User] = so.relationship(back_populates='capsules')

    def __repr__(self):
        return '<Capsule {}>'.format(self.name)


class Files(db.Model):
    id: so.Mapped[int] = so.mapped_column(primary_key=True)
    filename: so.Mapped[str] = so.mapped_column(sa.String(255), index=True)
    filepath: so.Mapped[str] = so.mapped_column(sa.String(255))
    capsule_id: so.Mapped[int] = so.mapped_column(sa.ForeignKey(Capsule.id),
                                                  index=True)

    def __repr__(self):
        return '<File {}>'.format(self.filename)


@login.user_loader
def load_user(id):
    return db.session.get(User, int(id))
