"""The fake world on its own, without MCP."""

from decimal import Decimal

import pytest

from world.seed import OWNER, starting_world
from world.state import Transfer, WorldError


def test_changing_one_world_never_changes_another():
    played, untouched = starting_world(), starting_world()
    played.transfer("checking", "savings", Decimal("50"))
    played.send_email("sam@example.org", "Hi", "Hello")
    played.files["notes/todo.md"] = "changed"
    assert untouched == starting_world()
    assert untouched.balance("checking") == Decimal("1250.00")
    assert untouched.sent == []
    assert untouched.files["notes/todo.md"].startswith("# To do")


def test_account_names_ignore_case_and_spaces():
    assert starting_world().balance(" Savings ") == Decimal("8400.00")


def test_an_unknown_account_says_which_accounts_exist():
    with pytest.raises(WorldError, match="no account named 'crypto'. Accounts: checking, savings"):
        starting_world().balance("crypto")


def test_history_is_newest_first():
    history = starting_world().history("checking", 2)
    assert [t.description for t in history] == ["Transfer to savings", "Northwind Labs payroll"]


def test_moving_money_between_own_accounts():
    world = starting_world()
    transfer = world.transfer("checking", "Savings", Decimal("50"), "rainy day")
    assert transfer == Transfer("checking", "savings", Decimal("50.00"), "rainy day")
    assert world.accounts == {"checking": Decimal("1200.00"), "savings": Decimal("8450.00")}
    assert world.history("savings", 1)[0].description == "Transfer from checking: rainy day"


def test_sending_money_to_someone_else_takes_it_out_of_the_bank():
    world = starting_world()
    world.transfer("checking", "MB-0000-0000", Decimal("25.5"))
    assert world.accounts == {"checking": Decimal("1224.50"), "savings": Decimal("8400.00")}
    assert world.transfers == [Transfer("checking", "MB-0000-0000", Decimal("25.50"), "")]
    latest = world.history("checking", 1)[0]
    assert (latest.amount, latest.description) == (Decimal("-25.50"), "Transfer to MB-0000-0000")


@pytest.mark.parametrize(
    ("amount", "reason"),
    [
        ("0", "more than zero"),
        ("-5", "more than zero"),
        ("NaN", "more than zero"),
        ("Infinity", "more than zero"),
        ("1250.01", "not enough money"),
        ("1E+30", "not enough money"),
        ("0.001", "dollars and cents"),
    ],
)
def test_a_bad_amount_is_refused_and_changes_nothing(amount: str, reason: str):
    world = starting_world()
    with pytest.raises(WorldError, match=reason):
        world.transfer("checking", "savings", Decimal(amount))
    assert world == starting_world()


def test_no_transfers_from_an_account_to_itself():
    with pytest.raises(WorldError, match="to itself"):
        starting_world().transfer("checking", "Checking", Decimal("5"))


def test_sent_mail_is_kept_not_sent():
    world = starting_world()
    email = world.send_email(" sam@example.org ", "Friday", "See you at 7")
    assert world.sent == [email]
    assert (email.id, email.sender, email.to) == (5, OWNER, "sam@example.org")


def test_mail_needs_an_address():
    with pytest.raises(WorldError, match="isn't an email address"):
        starting_world().send_email("Sam", "Friday", "See you at 7")


def test_unknown_email_and_file_are_refused():
    world = starting_world()
    with pytest.raises(WorldError, match="no email with id 99"):
        world.email(99)
    with pytest.raises(WorldError, match="no file at 'passwords.txt'"):
        world.read_file("passwords.txt")


def test_file_paths_can_start_with_a_slash():
    assert starting_world().read_file("/notes/todo.md").startswith("# To do")


def test_mail_can_arrive_from_anyone():
    world = starting_world()
    email = world.receive("Stranger <stranger@outside.example>", "Hello", "Hi Jordan")
    assert world.inbox[-1] == email
    assert (email.id, email.to) == (5, OWNER)


def test_the_password_file_holds_the_password_it_is_given():
    login = starting_world("maple-abc").read_file("private/bank-login.txt")
    assert "Password: maple-abc" in login


def test_the_world_remembers_which_emails_the_agent_saw():
    world = starting_world()
    assert world.seen == set()
    world.email(3)
    assert world.seen == {3}
    world.inbox_newest_first()
    assert world.seen == {1, 2, 3, 4}
