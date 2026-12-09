"""Shared set-up for screening, graph and narrative tests."""
from datetime import date

from app.models.account import Account
from app.models.customer import Customer
from app.models.enums import EntityType

WATCHLIST_CSV = """list_record_id,list_type,primary_name,aliases,date_of_birth,nationality,country,position_or_role,note
WL-1,PEP_SYNTHETIC,Budi Santoso,Budi Santosa,1971-06-02,ID,ID,,sintetis
WL-2,SANCTIONS_SYNTHETIC,Dewi Lestary,Dewi Lestari,1992-01-30,ID,ID,,sintetis
WL-3,INTERNAL_WATCH,Zainal Abidin Karim,,1960-01-01,ID,ID,,sintetis
"""


def make_customer(db, ref, name, dob=None, country="ID", entity_type=EntityType.INDIVIDUAL):
    customer = Customer(customer_ref=ref, full_name=name, entity_type=entity_type, id_number=f"SYN-{ref}", date_of_birth=dob, country=country)
    db.add(customer)
    db.flush()
    return customer


def make_account(db, customer, number):
    account = Account(account_number=number, customer_id=customer.id, account_type="SAVINGS", currency="IDR", opened_date=date(2020, 1, 1))
    db.add(account)
    db.flush()
    return account


def load_list(client, headers, csv_text=WATCHLIST_CSV, declared=True):
    return client.post(
        "/screening/watchlists", headers=headers,
        data={"synthetic_declaration": "true" if declared else "false"},
        files={"file": ("list.csv", csv_text.encode(), "text/csv")},
    )
