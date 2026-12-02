from pathlib import Path
from uuid import uuid4

import click
from flask.cli import with_appcontext
from werkzeug.datastructures import FileStorage

from extensions import db
from .geography import BOUNDARY_VERSION, REGION_SLUG
from .intake import ISLAND_PEAKS_SOURCE, commit_import, read_file
from .models import BackcountryRegion, ImportBatch


PROVENANCE = "Island Mountain Ramblers; DMWAS-supplied RDMW Island Peaks KMZ and Mount Waddington District Peaks workbook"
PERMISSION = "DMWAS confirmed permission to reuse and display this supplied peak snapshot."
SNAPSHOT = Path(__file__).with_name("data") / "island-peaks.csv"


@click.command("publish-island-peaks")
@click.option("--apply", is_flag=True, help="Publish the approved peak snapshot in this database.")
@with_appcontext
def publish_island_peaks(apply):
    """Review or publish the 157 peaks in the approved island snapshot."""
    try:
        with SNAPSHOT.open("rb") as stream:
            checksum, rows = read_file(FileStorage(stream, filename=SNAPSHOT.name), check_boundary=False)
        region = db.session.get(BackcountryRegion, REGION_SLUG)
        if region is None or not region.enabled or region.boundary_version != BOUNDARY_VERSION:
            raise ValueError("Enable the current Backcountry catalogue before publishing the snapshot.")

        batch = ImportBatch(id=uuid4().hex, source=ISLAND_PEAKS_SOURCE, provenance=PROVENANCE, licence=PERMISSION,
                            checksum=checksum, boundary_version=BOUNDARY_VERSION, rows=rows)
        db.session.add(batch)
        batch = commit_import(batch.id, None, str(region.edit_sequence), publish=True)
        created = sum(row["action"] == "create" for row in batch.rows)
        existing = len(rows) - created
        if apply and created:
            db.session.commit()
        else:
            db.session.rollback()
    except (OSError, ValueError) as error:
        db.session.rollback()
        raise click.ClickException(str(error)) from error

    click.echo(f"{'Published' if apply else 'Ready to publish'} {created} peaks. {existing} already imported.")
