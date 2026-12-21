# LoloTopo
A python service for parsing, storing, and renders climbing topos in multiple mediums for printing, interactive web topos, and more.

## Command-line interface

Use `lolo build` for one draw.io export and `lolo batch` for a collection. Start with **`lolo batch`** if you already have packages in `generated/`. It validates local files without connecting to PostgreSQL.

### Install and configure

From the repository root, activate your virtual environment and install the project in editable mode. These examples use PowerShell.

```powershell
python -m pip install -e .
lolo --help
lolo build --help
lolo batch --help
```

Set `TOPO_SOURCE_DIR` in the repository's `.env` to the **parent** of the source folders. Use an absolute path. Dropbox is optional. If you use a synced folder, make the files available offline.

```dotenv
TOPO_SOURCE_DIR=C:/guide/topos
```

Each immediate source folder needs a unique positive numeric suffix. For example, `split_rock_0020` assigns topo ID `20`. Keep unrelated directories outside this root.

```text
topos/
â”œâ”€â”€ split_rock_0020/          # Original draw.io export and photo
â”‚   â”œâ”€â”€ overlay.svg
â”‚   â””â”€â”€ image.jpg
â””â”€â”€ generated/                # Created by the builder
    â””â”€â”€ split_rock_0020/
        â”œâ”€â”€ overlay.svg
        â”œâ”€â”€ image.jpg
        â””â”€â”€ topo.json
```

### Build one topo

```powershell
lolo build split_rock_0020 --name "Split Rock" --subarea-id 7
```

Pass the folder name only. The builder looks for exactly one SVG and one JPEG or PNG. It reads draw.io metadata, uses the frame for alignment and writes a separate package under `generated/`. Supply your guide's actual subarea ID in place of the example value.

| Option | Meaning |
| --- | --- |
| `--name TEXT` | Override the display name derived from the folder. |
| `--area-id ID` | Set the guide area. An area-only topo needs no subarea. |
| `--subarea-id ID` | Write a positive subarea ID to the manifest. You can also add it before import. |
| `--match-by-order` | Allow positional matching when draw.io renumbers cells. First check that the embedded objects and rendered shapes are in the same order. Verify route assignments afterward. |

### Optional read-only Lolo guide lookup

Keep `DB_NAME=topo_db` for imports. For a guide on the same PostgreSQL server, add these settings to your local `.env`.

```dotenv
LOLO_DB_NAME=lolo_app_db
LOLO_RESOLVER_ENABLED=false
```

The guide engine inherits host, port, SSL mode, user and password from the corresponding `DB_*` values. Set `LOLO_DB_HOST`, `LOLO_DB_PORT` or `LOLO_DB_SSLMODE` to override them. For a dedicated reader, set **both** `LOLO_DB_USER` and `LOLO_DB_PASSWORD`. The reader needs CONNECT to lolo_app_db, USAGE on public and SELECT on public.route, public.area and public.subarea. The resolver starts and verifies a read-only transaction. It does not change role permissions.

```powershell
lolo resolve 166 167
```

Explicit lookups read the guide even if automation is disabled. Check the returned names, grades, area, subareas and route positions. Set `LOLO_RESOLVER_ENABLED=true` to enable automatic lookup.

- New builds and newly copied packages write resolved IDs and route order into the output manifest. Original files stay unchanged.
- Local previews still show only file contents. Existing outputs are skipped by `--build`. Trial and apply resolve in memory without rewriting those files. Existing database rows are not updated.
- Routes map to one area and zero or more subareas. Missing routes, conflicting locations, mixed assigned/unassigned subareas or multiple areas stop that package. Route-free topos need a manual location.
- Unique crag_order values are ranked from 1 per photo. Missing or tied values leave topo_order unset and add a review warning. Names and grades stay in the guide.
- Try `python -m app.importers.filesystem generated/bamma_02_0010 --trial` for an existing package that has not been committed yet. A trial reads the guide and rolls back the separate topo transaction.

### Inspect a generated topo before import

```powershell
lolo preview 20
lolo preview 20 --route 94
lolo preview 20 --guide
lolo preview 20 --no-open --output braxton-review.html
```

Use the numeric folder suffix. The command validates the local package in `TOPO_SOURCE_DIR/generated`, then opens a standalone browser page. It never writes to PostgreSQL or changes the manifest. By default it stays offline even when automatic resolution is enabled. Add `--guide` for read-only names, grades and ordering from Lolo.

1. Enable **Show photo bounds** to see the transformed image perimeter in cyan. Open **Coordinates** to check the viewBox and matrix. Compare landmarks with the source drawing. Press **O** to toggle the overlay and drag the opacity slider to check offsets.
2. Select a route, zoom with the wheel and drag to pan. Check **Lines only** to reveal gaps hidden by labels. Turn off **White lines with shadow** to inspect the exported strokes.
3. Select individual rows under **Inspect line segments**. A shared segment should belong to each of its routes. Check both branches, pitch markers and number boxes.
4. Review the manifest warnings. The preview does not mark them as reviewed. Fix any geometry errors in the original diagram before rebuilding.

Output defaults to a temporary HTML file. An explicit `--output` must be a new HTML file. Each page contains a copy of the photo and overlay. Keep it private and remove it when finished. Re-run the preview after rebuilding.

### Process a collection

Choose one mode per command. Preview always works offline. Building also works offline when automatic guide resolution is disabled.

| Command | What happens |
| --- | --- |
| `lolo batch --build` | Scan source folders. Build raw SVG and image pairs. Validate and copy existing three-file packages. Skip existing destinations. |
| `lolo batch` | Scan only `generated/`. Check files and report element counts, route links, area and subarea IDs and review issues. |
| `lolo batch --trial` | Insert each new package, read it back and roll back. Requires database write access. |
| `lolo batch --apply` | Commit eligible new packages individually. Earlier commits survive a later failure. |

For database modes, initialize the `topo` schema in `topo_db` and configure `DB_HOST`, `DB_PORT`, `DB_NAME=topo_db`, `DB_USER`, `DB_PASSWORD` and `DB_SSLMODE` in your local `.env`. Run `python test_connection.py` and `python test_orm.py` to check the target before writing.

#### Retry failed builds

After fixing source files, rerun `lolo batch --build`. If you verified the drawing order for specific renumbered exports, repeat the option with each topo ID. Unlike the single-folder flag, the batch flag takes an ID.

```powershell
lolo batch --build --match-by-order 14 --match-by-order 16 --match-by-order 17
lolo batch
```

This scans all source folders and allows order matching only for IDs 14, 16 and 17. Successful destinations are skipped. To rebuild a changed source, first move its previous generated package outside the scan tree and preserve any manual manifest edits. Rebuilding files does not update existing database rows.

#### Review and publish

1. Open each flagged `generated/<folder>/topo.json`. Supply a verified positive integer for `area_id`, `subarea_id` or both. For Bamma use `"area_id": 113, "subarea_id": null`. Without automatic lookup, new raw packages built in batch start with both IDs unset.
2. Check `validation.issues` against the drawing. Verify photo alignment and any route assignments made by order. Correct errors before acknowledging warnings.
3. Run `lolo batch --trial`. A successful rollback verifies the database round trip. A trial can pass with missing location IDs or unresolved warnings.
4. To publish, use `lolo batch --apply`. For example, after reviewing IDs 14 and 16, run `lolo batch --apply --reviewed 14 --reviewed 16`.

**`--reviewed` acknowledges warnings. It does not limit the import to those IDs.** All other eligible packages without warnings can also commit. Publication is blocked if both location IDs are missing. To commit just one reviewed package, use the single-package importer from the repository root instead.

```powershell
python -m app.importers.filesystem generated/split_rock_0020 --apply --reviewed
```

For an existing package, the single-package importer also accepts an area ID directly.

```powershell
python -m app.importers.filesystem generated/bamma_01_0009 --area-id 113 --trial
```

A command-line ID must agree with any corresponding manifest value. It applies to that run only. Batch runs read the manifests in `generated/`. Area-only imports store the ID on `topo.topo` and create zero `topo_subarea` rows.

### Read the batch report

| Status | Meaning |
| --- | --- |
| `BUILT` / `COPIED` | Created a package from raw files or copied a validated package. |
| `EXISTS` | The output folder already exists during build, or the topo ID already exists during a database run. |
| `READY` / `REVIEW` | Local checks passed. Review indicates a missing location or recorded warnings. |
| `ROLLED_BACK` / `IMPORTED` | The trial was undone or the import was committed. |
| `BLOCKED` | Publication needs an area or subarea ID or acknowledgement of the listed issues. |
| `FAILED` | Check the folder's error. Common causes include duplicate IDs, missing metadata, multiple photos or a checksum mismatch. |

Each folder gets its own result. A completed batch exits with code `1` if any folder failed or was blocked. Review warnings alone yield `0`. In PowerShell, inspect `$LASTEXITCODE` immediately after the command.
