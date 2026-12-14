"""
Manager class for handling apartment management operations.
"""

from datetime import datetime
from typing import List

from src.models import (
    Apartment,
    ApartmentEvent,
    ApartmentSettlement,
    Bill,
    Parameters,
    Tenant,
    TenantBlacklistEntry,
    TenantSettlement,
    Transfer,
)


class Manager:
    """
    Manager class responsible for loading data and providing methods
    to manage apartments, tenants, transfers, bills, and apartment events.

    Attributes:
    -----------
        parameters (Parameters): Configuration parameters with file paths and limits.
        apartments (dict[str, Apartment]): Loaded apartments mapped by apartment key.
        tenants (dict[str, Tenant]): Loaded tenants mapped by tenant ID.
        transfers (list[Transfer]): List of all financial transfers.
        bills (list[Bill]): List of all apartment bills.
        tenants_blacklist (list[TenantBlacklistEntry]): List of blacklisted tenants.
        apartment_events (list[ApartmentEvent]): List of reported apartment events.
    """

    def __init__(self, parameters: Parameters):
        self.parameters = parameters
        """Configuration parameters with JSON file paths and validation limits."""

        self.apartments = {}
        """Dictionary mapping apartment keys to Apartment objects."""

        self.tenants = {}
        """Dictionary mapping tenant IDs to Tenant objects."""

        self.transfers = []
        """List of Transfer objects representing tenant payments and refunds."""

        self.bills = []
        """List of Bill objects representing apartment utility and rent bills."""

        self.tenants_blacklist = []
        """List of TenantBlacklistEntry objects for restricted tenants."""

        self.apartment_events = []
        """List of ApartmentEvent objects representing maintenance or issue logs."""

        self.load_data()

    def load_data(self):
        """Load core domain data from JSON files specified in parameters."""
        self.apartments = Apartment.from_json_file(self.parameters.apartments_json_path)
        self.tenants = Tenant.from_json_file(self.parameters.tenants_json_path)
        self.transfers = Transfer.from_json_file(self.parameters.transfers_json_path)
        self.bills = Bill.from_json_file(self.parameters.bills_json_path)
        self.tenants_blacklist = TenantBlacklistEntry.from_json_file(
            self.parameters.tenants_blacklist_json_path
        )

    def load_additional_data(self):
        """Load additional data such as apartment events from JSON files."""
        self.apartment_events = ApartmentEvent.from_json_file(
            self.parameters.apartment_events_json_path
        )

    def generate_apartment_events_report(
        self, apartment_key: str, only_unsolved: bool = True
    ) -> List[ApartmentEvent]:
        """Generate a report of apartment events for a given apartment key.

        Args:
        ----
            apartment_key (str): Unique identifier of the apartment.
            only_unsolved (bool): If True, return only unsolved events. Defaults to True.

        Returns:
        -------
            List[ApartmentEvent]: Matching events for the specified apartment.

        Raises:
        ------
            ValueError: If the apartment_key does not exist.
        """
        if apartment_key not in self.apartments:
            raise ValueError("Apartment key does not exist")
        return [
            event
            for event in self.apartment_events
            if event.apartment == apartment_key
            and (not event.solved or not only_unsolved)
        ]

    def check_tenants_apartment_keys(self) -> bool:
        """Check if all tenants have valid apartment keys that exist in apartments data.

        Returns:
        -------
            bool: True if all tenants reference valid apartments, False otherwise.
        """
        for tenant in self.tenants.values():
            if tenant.apartment not in self.apartments:
                return False
        return True

    def get_apartment(self, apartment_key: str) -> Apartment | None:
        """Get an apartment by its key.

        Args:
        ----
            apartment_key (str): Unique identifier of the apartment.

        Returns:
        -------
            Apartment | None: The Apartment instance if found, otherwise None.
        """
        return self.apartments.get(apartment_key, None)

    def get_apartment_costs(
        self, apartment_key: str, year: int = None, month: int = None
    ) -> float | None:
        """Calculate the total costs for a given apartment, optionally filtered by year/month.

        Args:
        ----
            apartment_key (str): Unique identifier of the apartment.
            year (int, optional): Settlement year filter. Defaults to None.
            month (int, optional): Settlement month filter (1-12). Defaults to None.

        Returns:
        -------
            float | None: Total cost in PLN, or None if the apartment does not exist.

        Raises:
        ------
            ValueError: If month is outside the range 1-12.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.get_apartment_costs("apart-polanka", year=2025, month=1)
            910.0
        """
        if month is not None and (month < 1 or month > 12):
            raise ValueError("Month must be between 1 and 12")
        if apartment_key not in self.apartments:
            return None
        total_cost = 0.0
        for bill in self.bills:
            if (
                bill.apartment == apartment_key
                and (year is None or bill.settlement_year == year)
                and (month is None or bill.settlement_month == month)
            ):
                total_cost += bill.amount_pln
        return total_cost

    def get_settlement(
        self, apartment_key: str, year: int, month: int
    ) -> ApartmentSettlement | None:
        """Get the apartment settlement for a given apartment key, year, and month.

        Args:
        ----
            apartment_key (str): Unique identifier of the apartment.
            year (int): Settlement year.
            month (int): Settlement month (1-12).

        Returns:
        -------
            ApartmentSettlement | None: Settlement object or None if apartment does not exist.

        Raises:
        ------
            ValueError: If month is outside the range 1-12.
        """
        if month < 1 or month > 12:
            raise ValueError("Month must be between 1 and 12")
        if apartment_key not in self.apartments:
            return None
        total_cost = self.get_apartment_costs(apartment_key, year, month)
        if total_cost is None:
            return None

        return ApartmentSettlement(
            key=f"{apartment_key}-{year}-{month}",
            apartment=apartment_key,
            year=year,
            month=month,
            total_due_pln=total_cost,
        )

    def create_tenants_settlements(
        self, apartment_settlement: ApartmentSettlement
    ) -> List[TenantSettlement] | None:
        """Create equal per-tenant settlements based on an apartment settlement.

        Args:
        ----
            apartment_settlement (ApartmentSettlement): Summary settlement for the apartment.

        Returns:
        -------
            List[TenantSettlement] | None: List of individual tenant settlements, or None if apartment is invalid.

        Raises:
        ------
            ValueError: If apartment_settlement.month is outside the range 1-12.
        """
        if apartment_settlement.month < 1 or apartment_settlement.month > 12:
            raise ValueError("Month must be between 1 and 12")
        if apartment_settlement.apartment not in self.apartments:
            return None
        tenants_in_apartment = [
            tenant
            for tenant in self.tenants.values()
            if tenant.apartment == apartment_settlement.apartment
        ]
        if not tenants_in_apartment:
            return []

        return [
            TenantSettlement(
                tenant=tenant.name,
                apartment_settlement=apartment_settlement.key,
                month=apartment_settlement.month,
                year=apartment_settlement.year,
                total_due_pln=apartment_settlement.total_due_pln
                / len(tenants_in_apartment),
            )
            for tenant in tenants_in_apartment
        ]

    def get_debtors(self, apartment_key: str, year: int, month: int) -> List[str]:
        """Get a list of tenant names (debtors) for a given apartment, year, and month.

        Args:
        ----
            apartment_key (str): Unique identifier of the apartment.
            year (int): Settlement year.
            month (int): Settlement month (1-12).

        Returns:
        -------
            List[str]: Names of tenants whose paid transfers are lower than their due amount.

        Raises:
        ------
            ValueError: If month is outside the range 1-12.
        """
        if month < 1 or month > 12:
            raise ValueError("Month must be between 1 and 12")
        output = []
        settlement = self.get_settlement(apartment_key, year, month)
        tenant_settlements = self.create_tenants_settlements(settlement)

        for tenant_settlement in tenant_settlements:
            tenant_transfers = [
                transfer
                for transfer in self.transfers
                if self.tenants[transfer.tenant].name == tenant_settlement.tenant
                and transfer.settlement_year == year
                and transfer.settlement_month == month
            ]
            total_paid = sum(
                transfer.amount_pln
                for transfer in tenant_transfers
                if transfer.settlement_year == year
                and transfer.settlement_month == month
            )
            if total_paid < tenant_settlement.total_due_pln:
                output.append(tenant_settlement.tenant)
        return output

    def calculate_tax(self, year: int, month: int, tax_rate: float) -> float:
        """Calculate the rounded tax amount based on total income from transfers.

        Args:
        ----
            year (int): Settlement year.
            month (int): Settlement month.
            tax_rate (float): Tax rate as a decimal (e.g. 0.085 for 8.5%).

        Returns:
        -------
            float: Tax amount rounded to whole PLN.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.calculate_tax(year=2025, month=1, tax_rate=0.085)
            638.0
        """
        total_income = sum(
            transfer.amount_pln
            for transfer in self.transfers
            if transfer.settlement_year == year and transfer.settlement_month == month
        )
        return round(total_income * tax_rate, 0)

    def check_deposits(self) -> float:
        """Calculate the difference between collected deposits and required tenant deposits.

        Returns:
        -------
            float: Net deposit balance in PLN (negative means unpaid deposits remain).
        """
        total_deposits = 0.0
        total_due = 0.0
        for _, tenant in self.tenants.items():
            total_deposits += sum(
                transfer.amount_pln
                for transfer in self.transfers
                if self.tenants[transfer.tenant].name == tenant.name
                and transfer.type == "deposit"
            )
            total_due += tenant.deposit_pln

        return total_deposits - total_due

    def get_annual_balance(self, year: int) -> float:
        """Calculate the annual financial balance for a given year.

        Args:
        ----
            year (int): The year for which to calculate the balance.

        Returns:
        -------
            float: Total income from transfers minus total bills due in PLN.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.get_annual_balance(year=2025)
            6490.0
        """
        total_income = sum(
            transfer.amount_pln
            for transfer in self.transfers
            if transfer.settlement_year == year
        )
        total_due = sum(
            bill.amount_pln for bill in self.bills if bill.settlement_year == year
        )
        return total_income - total_due

    def has_any_bills(self, apartment_key: str, year: int, month: int) -> bool:
        """Check if there are any bills for a given apartment key, year, and month.

        Args:
        ----
            apartment_key (str): Unique identifier of the apartment.
            year (int): Settlement year.
            month (int): Settlement month (1-12).

        Returns:
        -------
            bool: True if at least one bill exists for the period, False otherwise.

        Raises:
        ------
            ValueError: If month is outside 1-12 or apartment_key does not exist.
        """
        if month < 1 or month > 12:
            raise ValueError("Month must be between 1 and 12")
        if apartment_key not in self.apartments:
            raise ValueError("Apartment key does not exist")
        return any(
            bill
            for bill in self.bills
            if bill.apartment == apartment_key
            and bill.settlement_year == year
            and bill.settlement_month == month
        )

    def check_transfers_amount_range(self) -> bool:
        """Check if all transfers have amounts within the configured min/max limits.

        Returns:
        -------
            bool: True if all transfers fall within allowed limits, False otherwise.
        """
        for transfer in self.transfers:
            if (
                transfer.amount_pln > self.parameters.max_transfer_pln
                or transfer.amount_pln < -self.parameters.max_refund_pln
            ):
                return False
        return True

    def check_tenant_blacklist(self, tenant_name: str) -> bool:
        """Check if a tenant is present on the blacklist.

        Args:
        ----
            tenant_name (str): Full name of the tenant.

        Returns:
        -------
            bool: True if the tenant is blacklisted, False otherwise.
        """
        return any(
            entry for entry in self.tenants_blacklist if entry.tenant == tenant_name
        )

    def check_transfers_tenant(self) -> bool:
        """Check if all transfers belong to existing tenants within their agreement years.

        Returns:
        -------
            bool: True if all transfers are valid, False otherwise.
        """
        for transfer in self.transfers:
            if transfer.tenant not in self.tenants:
                return False
            if (
                transfer.settlement_year is not None
                and transfer.settlement_month is not None
            ):
                agreement_from = self.tenants[transfer.tenant].date_agreement_from
                agreement_from = datetime.strptime(agreement_from, "%Y-%m-%d").date()
                agreement_to = self.tenants[transfer.tenant].date_agreement_to
                agreement_to = datetime.strptime(agreement_to, "%Y-%m-%d").date()
                if (transfer.settlement_year < agreement_from.year) or (
                    transfer.settlement_year > agreement_to.year
                ):
                    return False

        return True
