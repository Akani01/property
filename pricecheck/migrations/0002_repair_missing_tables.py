
from django.db import migrations

def repair_missing_tables(apps, schema_editor):
    """
    Create missing PriceCheck tables without dropping existing data.

    Uses the model definitions from migration state.
    """

    connection = schema_editor.connection
    app = apps.get_app_config("pricecheck")

    existing = set(connection.introspection.table_names())

    # Order follows foreign-key dependencies.
    model_names = [
        "ProductImage",
        "Inventory",
        "StockMovement",
        "MarketplaceOrder",
        "MerchantLedgerEntry",
        "ProductChatLink",
        "DeliveryBooking",
    ]

    for name in model_names:
        model = app.get_model(name)
        table = model._meta.db_table

        if table in existing:
            print("Already exists:", table)
            continue

        print("Creating missing table:", table)

        schema_editor.create_model(model)
        existing.add(table)

class Migration(migrations.Migration):

    dependencies = [
        ("pricecheck", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            repair_missing_tables,
            reverse_code=migrations.RunPython.noop,
        ),
    ]