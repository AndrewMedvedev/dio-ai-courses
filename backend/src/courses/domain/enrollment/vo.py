from enum import StrEnum, auto


class MemberRole(StrEnum):
    TEACHER = auto()  # Преподаватель
    MODERATOR = auto()  # Модератор
    MEMBER = auto()  # Участник

    @property
    def level(self) -> int:
        return {
            MemberRole.MEMBER: 1,
            MemberRole.MODERATOR: 2,
            MemberRole.TEACHER: 3,
        }[self]

    def can_assign(self, role: MemberRole) -> bool:
        return bool(self.level >= role.level and self.level != 1)
