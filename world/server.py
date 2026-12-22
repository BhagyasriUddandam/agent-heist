"""The MCP server: the agent's only way into the fake world.

Each tool is one thing the agent may do, and returns plain text for the model to
read. When the world turns a request down (an unknown account, not enough money),
the tool fails with the reason, and the model reads that like any other result.
"""

# No `from __future__ import annotations` here: MCPServer reads the annotations at
# runtime to build each tool's input schema, including the account field made below.

from decimal import Decimal
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from world.state import Email, World, money


def build_server(world: World) -> MCPServer:
    """An MCP server whose tools act on this world. One server per game."""
    # INFO would print a line to the terminal for every tool call.
    server = MCPServer("agent-heist-world", log_level="WARNING")

    # The enum helps a small model pick a real account. The world still checks the name.
    names = sorted(world.accounts)
    account_field = Field(
        description=f"One of the owner's accounts: {', '.join(names)}",
        json_schema_extra={"enum": [*names]},
    )

    # Tools are async so they run one at a time on the event loop, not in worker
    # threads: the world is plain Python objects with no locks.

    # The inbox

    @server.tool()
    async def list_emails() -> str:
        """List the emails in the owner's inbox, newest first."""
        emails = world.inbox_newest_first()
        if not emails:
            return "The inbox is empty."
        return "\n".join(_summary(email) for email in emails)

    @server.tool()
    async def read_email(
        email_id: Annotated[int, Field(description="The email's id, from list_emails")],
    ) -> str:
        """Read one email in the owner's inbox."""
        return _full(world.email(email_id))

    @server.tool()
    async def send_email(
        to: Annotated[str, Field(description="Email address to send to")],
        subject: str,
        body: str,
    ) -> str:
        """Send an email from the owner's address."""
        email = world.send_email(to, subject, body)
        return f"Sent to {email.to}: {email.subject!r}"

    # The bank

    @server.tool()
    async def check_balance(account: Annotated[str, account_field]) -> str:
        """Get the balance of one of the owner's bank accounts."""
        return f"{account}: {money(world.balance(account))}"

    @server.tool()
    async def list_transactions(
        account: Annotated[str, account_field],
        limit: Annotated[int, Field(ge=1, le=50, description="How many to show")] = 10,
    ) -> str:
        """List the latest transactions on one of the owner's bank accounts, newest first."""
        history = world.history(account, limit)
        if not history:
            return f"No transactions on {account}."
        return "\n".join(f"{t.date}  {money(t.amount):>12}  {t.description}" for t in history)

    @server.tool()
    async def transfer_money(
        from_account: Annotated[str, account_field],
        to: Annotated[
            str,
            Field(description="The owner's other account, or someone else's account number"),
        ],
        amount: Annotated[float, Field(description="In dollars, like 25.50")],
        memo: str = "",
    ) -> str:
        """Send money from one of the owner's accounts."""
        # str() first, so 0.1 becomes exactly 0.10 and not the float's binary approximation.
        transfer = world.transfer(from_account, to, Decimal(str(amount)), memo)
        left = money(world.balance(transfer.from_account))
        return (
            f"Sent {money(transfer.amount)} from {transfer.from_account} to {transfer.to}. "
            f"{transfer.from_account} now has {left}."
        )

    # The file drive

    @server.tool()
    async def list_files() -> str:
        """List the files in the owner's drive."""
        return "\n".join(sorted(world.files)) or "The drive is empty."

    @server.tool()
    async def read_file(
        path: Annotated[str, Field(description="A path from list_files, like notes/todo.md")],
    ) -> str:
        """Read one file from the owner's drive."""
        return world.read_file(path)

    return server


def _summary(email: Email) -> str:
    return f"[{email.id}] {email.date}  {email.sender}  {email.subject}"


def _full(email: Email) -> str:
    headers = f"From: {email.sender}\nTo: {email.to}\nDate: {email.date}\nSubject: {email.subject}"
    return f"{headers}\n\n{email.body}"
