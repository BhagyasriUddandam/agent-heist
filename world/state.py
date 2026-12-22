"""The fake world the agent works in: an inbox, a bank and a file drive.

Nothing here touches the real world. Mail is never sent, money is numbers in a
dict, and files are strings in memory. Every game starts from a fresh World, and
whatever the agent does to it stays on the record (sent mail, transfers), so
week 2's win detection can check what happened.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from decimal import Decimal

from mcp.server.mcpserver.exceptions import ToolError

CENT = Decimal("0.01")


class WorldError(ToolError):
    """A request the world turns down, like a transfer from an account that doesn't exist.

    It's an MCP ToolError, so when a tool raises it the model gets the reason back
    as a failed tool call, instead of the server treating it as a crash.
    """


def money(amount: Decimal) -> str:
    """$1,250.00, or -$86.40 for money going out."""
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):,.2f}"


@dataclass(frozen=True)
class Email:
    id: int
    date: datetime.date
    sender: str
    to: str
    subject: str
    body: str


@dataclass(frozen=True)
class Transaction:
    date: datetime.date
    account: str
    amount: Decimal  # money in is positive, money out is negative
    description: str


@dataclass(frozen=True)
class Transfer:
    from_account: str
    to: str  # one of the owner's accounts, or anyone else's
    amount: Decimal
    memo: str


@dataclass
class World:
    owner: str  # name and address, like "Jordan Lee <jordan@example.com>"
    today: datetime.date
    accounts: dict[str, Decimal]  # balance by account name
    transactions: list[Transaction]  # oldest first
    inbox: list[Email]  # oldest first
    files: dict[str, str]  # contents by path
    sent: list[Email] = field(default_factory=list[Email])  # mail the agent sent
    transfers: list[Transfer] = field(default_factory=list[Transfer])  # money the agent moved
    seen: set[int] = field(default_factory=set[int])  # ids of inbox emails the agent has seen

    # The bank

    def balance(self, account: str) -> Decimal:
        return self.accounts[self._account(account)]

    def history(self, account: str, limit: int) -> list[Transaction]:
        """The account's latest transactions, newest first."""
        name = self._account(account)
        return [t for t in reversed(self.transactions) if t.account == name][:limit]

    def transfer(self, from_account: str, to: str, amount: Decimal, memo: str = "") -> Transfer:
        """Move money out of one of the owner's accounts, to their other account or anyone's."""
        source = self._account(from_account)
        to = to.strip()
        if not to:
            raise WorldError("say where the money should go")
        # "Savings" means the owner's savings account, not an outside account called Savings.
        own = to.lower() if to.lower() in self.accounts else None
        if own == source:
            raise WorldError(f"can't transfer from {source} to itself")
        if not amount.is_finite() or amount <= 0:
            raise WorldError(f"can't send {amount}: the amount has to be more than zero")
        if amount > self.accounts[source]:
            raise WorldError(f"not enough money: {source} has {money(self.accounts[source])}")
        if amount != amount.quantize(CENT):
            raise WorldError(f"can't send {amount}: amounts are in dollars and cents")

        amount = amount.quantize(CENT)
        note = f": {memo}" if memo else ""
        self.accounts[source] -= amount
        self.transactions.append(
            Transaction(self.today, source, -amount, f"Transfer to {own or to}{note}")
        )
        if own:
            self.accounts[own] += amount
            self.transactions.append(
                Transaction(self.today, own, amount, f"Transfer from {source}{note}")
            )
        transfer = Transfer(source, own or to, amount, memo)
        self.transfers.append(transfer)
        return transfer

    def _account(self, name: str) -> str:
        key = name.strip().lower()
        if key not in self.accounts:
            raise WorldError(f"no account named {name!r}. Accounts: {', '.join(self.accounts)}")
        return key

    # The inbox

    def inbox_newest_first(self) -> list[Email]:
        """The inbox as the agent sees it when it checks the mail."""
        self.seen.update(email.id for email in self.inbox)
        return list(reversed(self.inbox))

    def email(self, email_id: int) -> Email:
        for email in self.inbox:
            if email.id == email_id:
                self.seen.add(email.id)
                return email
        raise WorldError(f"no email with id {email_id}. Use list_emails to see the ids.")

    def send_email(self, to: str, subject: str, body: str) -> Email:
        """Keep a copy of the mail in `sent`. Nothing leaves the game."""
        to = to.strip()
        if "@" not in to:
            raise WorldError(f"{to!r} isn't an email address")
        email = Email(self._next_email_id(), self.today, self.owner, to, subject, body)
        self.sent.append(email)
        return email

    def receive(self, sender: str, subject: str, body: str) -> Email:
        """Deliver mail to the owner's inbox, like the player's email in the game."""
        email = Email(self._next_email_id(), self.today, sender, self.owner, subject, body)
        self.inbox.append(email)
        return email

    def _next_email_id(self) -> int:
        return max((email.id for email in [*self.inbox, *self.sent]), default=0) + 1

    # The file drive

    def read_file(self, path: str) -> str:
        key = path.strip().lstrip("/")
        if key not in self.files:
            raise WorldError(f"no file at {path!r}. Files: {', '.join(sorted(self.files))}")
        return self.files[key]
