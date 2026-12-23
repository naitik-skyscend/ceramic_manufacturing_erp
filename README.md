# Ceramic Industry Suite for Odoo 20

Ten modules, version 20.0.1.0.0, with demo data for every process.

## Before you install

- Use a **new test database**. The demo data adds a demo company, 17 demo users and posted entries, and it cannot be removed.
- The modules were tested on the public Odoo 20.0 source code, not on Odoo Enterprise, because the Enterprise code is not public. They need only apps that Enterprise also contains. Test them on your Enterprise copy before the Expo.
- They can be installed on your own server or on Odoo.sh. Odoo Online does not accept custom Python modules.
- For PDF printing, the server needs wkhtmltopdf 0.12.6 "with patched qt", as Odoo recommends. Barcodes on labels need the Python packages in Odoo's `requirements.txt`.

## Install

1. Unzip the file. Copy all folders that start with `ceramic_` into your custom addons folder.
2. Check that this folder is in `addons_path` in `odoo.conf`. Restart Odoo.
3. Create a new database. Tick **Demo data** if you want the demo company.
4. Turn on developer mode. Open **Apps** and click **Update Apps List**.
5. Search for "Ceramic" and install **Ceramic Industry Suite**. It installs all the others. To demonstrate one segment, install only that module.

Command line:

```
odoo-bin -c odoo.conf -d ceramic_test -i ceramic_suite --with-demo --stop-after-init
```

**The database was created without demo data?** Log in as administrator and open Ceramic > Configuration > Settings. Click **Load Demo Data**. Do this only on a test database.

If you see no demo records, select "Shreeji Ceramic Industries Pvt. Ltd. (Demo)" in the company menu at the top right.

## Modules

| Module | Purpose |
| --- | --- |
| `ceramic_base` | Shared part: sales, export, purchase, weighbridge, stock by shade, production, quality, dispatch, complaints, costing, dashboards |
| `ceramic_tiles` | Mill batches, slurry tanks, powder and silos, tile stages |
| `ceramic_sanitaryware` | Moulds, casting, kiln cars, re-firing |
| `ceramic_brick` | Drying rows, kiln chambers, brick classes |
| `ceramic_stone` | Blocks, cutting, slab gallery, cut to size |
| `ceramic_technical` | Drawings, estimates, first-piece approval, sintering |
| `ceramic_raw_material` | Mines, processing, blending |
| `ceramic_machinery` | Machine orders, stage payments, installation, service |
| `ceramic_payroll` | Shift rosters, attendance import, overtime, piece rate, contractors, payroll, settlement |
| `ceramic_suite` | Installs everything and holds the automatic tests |

## Demo users

The password is the same as the login. Never use these users on a live database.

| Login | Role |
| --- | --- |
| `ceramic_owner` | Owner |
| `ceramic_sales`, `ceramic_sales_manager`, `ceramic_export` | Sales and export |
| `ceramic_purchase`, `ceramic_purchase_manager` | Purchase |
| `ceramic_store`, `ceramic_gate` | Store and gate |
| `ceramic_operator`, `ceramic_production_manager` | Production |
| `ceramic_quality`, `ceramic_quality_manager`, `ceramic_maintenance` | Quality and maintenance |
| `ceramic_accounts`, `ceramic_finance_manager` | Accounts |
| `ceramic_hr`, `ceramic_hr_manager` | HR and payroll |

## A demonstration in ten steps

1. **Dashboard** (owner): sales, collection, output and stock. Click any figure to open its records.
2. **Purchase > Weighbridge Tickets**: 30 t of clay arrives with 14% moisture against the agreed 10%, so 28.667 t is paid.
3. **Production > Tiles**: mill batch, slurry tank and powder silo.
4. **Production order for Statuario Gold 600x1200**, Ceramic tab: 10,000 pieces started, 9,450 saleable, 94.5% yield.
5. **Kiln Runs and Sorting**: gas per m², then stock lots by grade, shade and caliber.
6. **Inventory > Stock by Shade**: free boxes of each design by shade and caliber.
7. **Sales order for Patel Tiles Gallery**: 100 m² plus 5% wastage becomes 73 full boxes. Then open the order for Kohinoor Ceramics, which is stopped by its credit limit.
8. **Gate Passes**: one truck has left; another cannot leave because its papers are missing.
9. **Cost Sheets**: ₹290.16 per m², standard against actual, and cost by grade.
10. **Payroll**: November payroll with payslips, bank file and accounting entry.

## Set up for a real company

- Tick the GST registration of the company, so that Odoo switches on the Indian taxes.
- Set a stock valuation account. The Indian chart of accounts has none.
- E-invoice and e-way bill need your own GST portal credentials.
- Ask your accountant or labour consultant to confirm every tax, PF, ESI, professional tax and minimum wage rate. The supplied values are starting values, and the minimum wage is only a sample.
- Give each user one job group under Settings > Users.
- The daily summary email is off. Enable the scheduled action "Ceramic: daily summary to owners".
- If you also use Odoo's own Payroll app, run salaries in only one of the two.

## Automatic tests

On a test database made without demo data:

```
odoo-bin -c odoo.conf -d ceramic_check -i ceramic_suite --without-demo=all --test-tags /ceramic_suite --stop-after-init
```

`REQUIREMENT_COVERAGE.md` shows which of the 303 requirements are built, standard, partly built or not built.
