# Requirement coverage

Each of the 303 requirements in the requirement document, compared with the modules.

| Status | Requirements | Meaning |
| --- | ---: | --- |
| Built | 232 | Made in these modules |
| Standard Odoo | 35 | Done by a normal Odoo feature, set up or used as it is |
| Enterprise app | 4 | Install the named Enterprise app |
| Partly built | 28 | Works, with the limit named in the list |
| Not built | 4 | Not available yet |

## Not built

| No. | Requirement | Note |
| --- | --- | --- |
| SAL-04 | Revise a quotation and keep old versions | Duplicate the quotation; versions are not linked |
| ACC-11 | Track bank limits, loans and stock statements for the bank | No loan register or bank stock statement |
| ACC-13 | Show expected cash for the next 13 weeks | Dashboard shows cash, dues and cheques; no 13-week forecast |
| SYS-11 | Stay quick with 5,000 products, 100,000 lots and 100 users | Not tested with this volume |

## Partly built

| No. | Requirement | Note |
| --- | --- | --- |
| GEN-06 | Set approval limits by amount and role for sales, purchase, discount and payment | Discount, credit, purchase request, weight and stock approvals are built. Purchase orders use Odoo amount approval. No payment approval |
| GEN-07 | Use English on screen, with Hindi and Gujarati possible later | English only; texts are ready for translation |
| PRD-18 | Suggest a similar design when the requested one is out of stock | Similar designs are linked and shown on the design; no pop-up on the order |
| SAL-14 | Keep a yearly rate contract with quantity and delivery schedule for projects | Use one order with part deliveries; no contract screen |
| SAL-15 | Run schemes: quantity slab, turnover discount, free boxes and year-end target | Quantity and turnover discount built. Free boxes through Odoo loyalty programs |
| PUR-03 | Approve purchase orders by amount and category | By amount only, not by category |
| PUR-08 | Deduct for impurity, oversize or failed tests, using agreed slabs | Deduction % is typed with a reason; no slab table |
| INV-04 | Never mix shades, calibers or grades on one pallet | A lot holds one shade, caliber and grade and labels follow the lot; there is no pallet record that blocks mixing |
| INV-08 | Handle loose pieces from an opened box | As a fraction of a box |
| INV-10 | Count stock by area and approve differences by value | Odoo counts; approval by value is built only for heaps |
| INV-12 | Issue oldest material first, and warn before glaze, ink or chemicals expire | Expiry is stored on the lot and oldest-first is standard; no automatic warning |
| INV-15 | Track pallets, bags and crates that must come back | Through returnable gate passes; no balance per customer |
| INV-18 | Suggest clearing leftover shades to buyers who accept small lots | Leftover filter and a buyer flag; no automatic suggestion |
| MCH-06 | Sell spares by machine model and serial number | Spares list by model; serial number is on the machine order |
| MNT-04 | Issue spares to a job and record its full cost | Parts through repair or stock moves; no single job cost sheet |
| MNT-05 | Plan yearly kiln shutdown with tasks, vendors and spares | As a project or planned maintenance |
| ENG-02 | Divide usage by department, kiln, line and product using a fair rule | Meters by line, kiln and segment; no automatic sharing of common meters |
| DSP-01 | Plan loads by truck capacity, route, customer and weight | Weight checked against truck capacity; no route planning screen |
| DSP-07 | Record loading team and pay by box, pallet or tonne | Team and boxes recorded; paid through a contractor bill by quantity |
| DSP-10 | Check freight bills against agreed rates | Agreed and billed freight side by side; no automatic hold |
| CST-07 | Test “what if” prices for gas, clay, yield and exchange rate | Fuel, material and yield; not exchange rate |
| HRM-10 | Manage canteen, hostel, transport and their deductions | Deductions only |
| DSH-04 | Filter by company, plant, segment, size, grade and date | Company, plant, segment and date; size and grade by opening the records |
| DSH-07 | Send alerts for low yield, high gas use, credit limit, low stock and expiring licences | Tasks for low yield, approvals and expiring licences. The others show as red figures on the dashboard |
| SYS-02 | Limit a user to their company and plant | Company is enforced; plant is a filter only |
| SYS-03 | Hide cost, margin, salary and recipe from unauthorised users | Hidden on all ceramic screens. The cost field on the standard product form follows Odoo rules |
| SYS-07 | Use simple screens on a tablet at the press, kiln, sorting line and gate | Standard Odoo responsive screens; no special touch screens |
| SYS-09 | Import sorting line, weighbridge and attendance files | Attendance file import is built; sorting and weighbridge files use the standard list import |

## Enterprise app

| No. | Requirement | Note |
| --- | --- | --- |
| GEN-08 | Move stock between our two companies with matching sale and purchase entries | Inter-company rules |
| ACC-07 | Send customer statements and payment reminders | Payment follow-up |
| ACC-10 | Keep fixed assets with depreciation for kilns, presses and moulds | Assets |
| ACC-12 | Compare budget with actual by department | Budgets |

## Full list

| No. | Requirement | Level | Status | Where or how |
| --- | --- | --- | --- | --- |
| GEN-01 | Keep our two companies separate, with a combined view for the owner | Basic | Standard Odoo | Companies, consolidated by selecting both companies |
| GEN-02 | Set up each plant, depot, showroom and yard with its own address and GST number | Basic | Standard Odoo | Companies and warehouses |
| GEN-03 | Switch segments on or off, so a tile company does not see brick screens | Basic | Built | Settings, base module |
| GEN-04 | Use separate number series by company, document type and financial year | Basic | Built | Settings, base module |
| GEN-05 | Set up shifts, weekly offs, holidays and kiln shutdown days | Basic | Standard Odoo | Shifts are built; holidays and shutdown days use working schedules |
| GEN-06 | Set approval limits by amount and role for sales, purchase, discount and payment | Intermediate | Partly built | Discount, credit, purchase request, weight and stock approvals are built. Purchase orders use Odoo amount approval. No payment approval |
| GEN-07 | Use English on screen, with Hindi and Gujarati possible later | Intermediate | Partly built | English only; texts are ready for translation |
| GEN-08 | Move stock between our two companies with matching sale and purchase entries | Advanced | Enterprise app | Inter-company rules |
| PRD-01 | Create products by segment, category, brand, collection and design name | Basic | Built | Product > Ceramic tab, Designs |
| PRD-02 | Record tile size, thickness, surface (glossy, matt, satin, carving, polished), body type and use (wall, floor, parking, outdoor) | Basic | Built | Product > Ceramic tab, Designs |
| PRD-03 | Record pieces per box, m² per box, box weight, boxes per pallet and pallets per container | Basic | Built | Product > Ceramic tab, Designs |
| PRD-04 | Enter quantity in box, piece, m² or sq ft and see the others at once | Basic | Built | Product > Ceramic tab, Designs |
| PRD-05 | Keep separate stock and price for Premium, Standard and Commercial grades | Basic | Built | Product > Ceramic tab, Designs |
| PRD-06 | Store photo, room preview, technical sheet and test certificate on each design | Basic | Built | Product > Ceramic tab, Designs |
| PRD-07 | Give every product an internal code, customer code, barcode and HSN code | Basic | Built | Product > Ceramic tab, Designs |
| PRD-08 | Record sanitaryware type, trap type and size, flush volume, colour and fittings included | Basic | Built | Product > Ceramic tab, Designs |
| PRD-09 | Sell sanitaryware as a set, such as closet, cistern, seat cover and fittings, while stock is kept by piece | Intermediate | Standard Odoo | Kit bill of materials (demo set included) |
| PRD-10 | Record brick size, strength class, density and pieces per 1,000 | Basic | Built | Product > Ceramic tab, Designs |
| PRD-11 | Record stone type, finish, thickness, origin and quarry. Each slab keeps its own length and width | Basic | Built | Product > Ceramic tab, Designs |
| PRD-12 | Record drawing number, revision, tolerance, material grade and density for technical ceramics | Basic | Built | Product > Ceramic tab, Designs |
| PRD-13 | Record chemical and physical limits for each raw material | Intermediate | Built | Product > Ceramic tab, Designs |
| PRD-14 | Record model, capacity, power, warranty and spare parts list for machinery | Basic | Built | Product > Ceramic tab, Designs |
| PRD-15 | Follow a design from idea to sample, approval, launch, slow-moving and discontinued | Intermediate | Built | Product > Ceramic tab, Designs |
| PRD-16 | Stop new production of a discontinued design but keep selling its stock | Intermediate | Built | Product > Ceramic tab, Designs |
| PRD-17 | Link matching products: wall base, dark, light, highlighter, border and step tile | Intermediate | Built | Product > Ceramic tab, Designs |
| PRD-18 | Suggest a similar design when the requested one is out of stock | Advanced | Partly built | Similar designs are linked and shown on the design; no pop-up on the order |
| CRM-01 | Record enquiries from expo, dealer, website, phone, architect and field visit | Basic | Built | Ceramic > Sales, CRM |
| CRM-02 | At the expo, quickly enter visitor name, company, country, segment, designs liked and next step | Basic | Built | Ceramic > Sales, CRM |
| CRM-03 | Classify customers as dealer, sub-dealer, distributor, builder, architect, government, retail, exporter or contract-brand buyer | Basic | Built | Ceramic > Sales, CRM |
| CRM-04 | Give each dealer a territory, salesperson, price list, payment terms, transporter and credit limit | Basic | Built | Ceramic > Sales, CRM |
| CRM-05 | Record architect or influencer against a project and pay the agreed commission | Intermediate | Built | Ceramic > Sales, CRM |
| CRM-06 | Track large projects by site, consultant, expected quantity, competitor and delivery phases | Intermediate | Built | Ceramic > Sales, CRM |
| CRM-07 | Plan dealer visits and record the result, order and collection promise | Intermediate | Built | Ceramic > Sales, CRM |
| CRM-08 | Set monthly targets by salesperson, dealer, territory and product group | Intermediate | Built | Ceramic > Sales, CRM |
| CRM-09 | Show dealers who have not ordered for a chosen number of days | Advanced | Built | Ceramic > Sales, CRM |
| SMP-01 | Request, approve, send and follow up samples, and record which became orders | Basic | Built | Sales > Sample Requests |
| SMP-02 | Keep sample stock separate from sale stock | Basic | Built | Sales > Sample Requests |
| SMP-03 | Track display boards, stands and catalogues given to dealers, including returnable ones | Intermediate | Built | Sales > Sample Requests |
| SMP-04 | Report sample cost against the orders won | Advanced | Built | Sales > Sample Requests |
| SAL-01 | Make a quotation with design photo, size, grade, boxes, m², rate, discount, freight and tax | Basic | Built | Sales order, Ceramic tab |
| SAL-02 | Quote per box, m², sq ft, piece, set, tonne or 1,000 bricks | Basic | Built | Sales order, Ceramic tab |
| SAL-03 | Keep price lists by customer type, region, grade, quantity and date | Basic | Standard Odoo | Price lists |
| SAL-04 | Revise a quotation and keep old versions | Basic | Not built | Duplicate the quotation; versions are not linked |
| SAL-05 | Round requested m² up to full boxes and add an optional wastage percentage | Basic | Built | Sales order, Ceramic tab |
| SAL-06 | See free stock by grade, shade and caliber while entering the order | Basic | Built | Sales order, Ceramic tab |
| SAL-07 | Supply one shade and caliber per order line, unless the customer agrees to a mix in writing | Basic | Built | Sales order, Ceramic tab |
| SAL-08 | Reserve a chosen shade for an order until a set date, then release it automatically | Intermediate | Built | Sales order, Ceramic tab |
| SAL-09 | Stop an order when credit limit or overdue days are crossed, until an authorised person approves it | Basic | Built | Sales order, Ceramic tab |
| SAL-10 | Send discounts beyond the salesperson’s limit for approval | Intermediate | Built | Sales order, Ceramic tab |
| SAL-11 | Take an advance and link it to the order | Basic | Standard Odoo | Down payment invoice |
| SAL-12 | Produce to order when stock is short, showing the expected date | Basic | Standard Odoo | Make to order with expected date |
| SAL-13 | Deliver one order in parts and show the pending quantity | Basic | Standard Odoo | Part deliveries |
| SAL-14 | Keep a yearly rate contract with quantity and delivery schedule for projects | Intermediate | Partly built | Use one order with part deliveries; no contract screen |
| SAL-15 | Run schemes: quantity slab, turnover discount, free boxes and year-end target | Intermediate | Partly built | Quantity and turnover discount built. Free boxes through Odoo loyalty programs |
| SAL-16 | Calculate scheme money due to each dealer and issue a credit note after approval | Intermediate | Built | Sales order, Ceramic tab |
| SAL-17 | Handle freight as paid, to-pay, included or charged extra | Basic | Built | Sales order, Ceramic tab |
| SAL-18 | Pack under a customer’s own brand with their box artwork and code | Intermediate | Built | Sales order, Ceramic tab |
| SAL-19 | Sell slabs by selecting exact slabs or a full bundle with photos and actual measure | Intermediate | Built | Sales order, Ceramic tab |
| SAL-20 | Calculate salesperson, agent and dealer commission on sale or on collection | Intermediate | Built | Sales order, Ceramic tab |
| SAL-21 | Take returns with reason, inspect them, then put them in stock, a lower grade or scrap | Basic | Built | Sales order, Ceramic tab |
| SAL-22 | Show the expected margin on each line to managers only | Advanced | Built | Sales order, Ceramic tab |
| EXP-01 | Sell in USD, EUR, AED and other currencies with delivery terms such as FOB and CIF | Basic | Standard Odoo | Currencies and delivery terms |
| EXP-02 | Prepare proforma invoice, commercial invoice, packing list, and certificate request letters | Basic | Built | Export > Shipments |
| EXP-03 | Plan each container by boxes, pallets, net and gross weight, and warn when over the limit | Intermediate | Built | Export > Shipments |
| EXP-04 | Record container, seal, vessel, booking, port, shipping bill and bill of lading | Basic | Built | Export > Shipments |
| EXP-05 | Print customer marks, country of origin and pallet labels | Basic | Built | Export > Shipments |
| EXP-06 | Track letter of credit terms, expiry, document dates and bank payment | Intermediate | Built | Export > Shipments |
| EXP-07 | Export under bond (LUT) or with tax paid | Basic | Built | Export > Shipments |
| EXP-08 | Track duty drawback and other export benefits until received | Advanced | Built | Export > Shipments |
| EXP-09 | Show profit per container after freight, clearing, commission and exchange difference | Advanced | Built | Export > Shipments |
| PUR-01 | Let departments raise a purchase request with item, quantity, date and reason | Basic | Built | Purchase, Weighbridge Tickets |
| PUR-02 | Ask several vendors for rates and compare price, freight, quality and delivery | Basic | Standard Odoo | Alternative purchase orders |
| PUR-03 | Approve purchase orders by amount and category | Basic | Partly built | By amount only, not by category |
| PUR-04 | Keep yearly rate contracts for clay, feldspar, packing and gas | Intermediate | Standard Odoo | Purchase agreements |
| PUR-05 | Buy clay and minerals by truck with mine, royalty pass and vehicle details | Basic | Built | Purchase, Weighbridge Tickets |
| PUR-06 | Record gross, empty and net weight, and compare them with the vendor’s weight | Basic | Built | Purchase, Weighbridge Tickets |
| PUR-07 | Pay on dry weight by deducting moisture above the agreed percentage | Basic | Built | Purchase, Weighbridge Tickets |
| PUR-08 | Deduct for impurity, oversize or failed tests, using agreed slabs | Intermediate | Partly built | Deduction % is typed with a reason; no slab table |
| PUR-09 | Allow a weight difference limit and hold payment when it is crossed | Intermediate | Built | Purchase, Weighbridge Tickets |
| PUR-10 | Match order, receipt, lab result and bill before payment | Basic | Built | Purchase, Weighbridge Tickets |
| PUR-11 | Import machines, inks and zircon with customs duty, clearing and freight added to cost | Intermediate | Standard Odoo | Landed costs |
| PUR-12 | Buy finished goods from other factories, checked and packed under our brand | Basic | Standard Odoo | Resale purchase with receipt test |
| PUR-13 | Send goods outside for polishing, cutting, third firing or decoration, and receive them back | Basic | Standard Odoo | Subcontracting |
| PUR-14 | Send rejected material back with a debit note | Basic | Standard Odoo | Return and debit note |
| PUR-15 | Rate vendors on quality, delivery, price and weight difference | Advanced | Built | Purchase, Weighbridge Tickets |
| PUR-16 | Control capital purchases against a budget | Advanced | Built | Purchase, Weighbridge Tickets |
| INV-01 | Keep separate places for clay yard, silo, glaze store, work in progress, kiln waiting, finished goods, samples, breakage and scrap | Basic | Built | Inventory, Stock by Shade |
| INV-02 | See finished stock by design, size, grade, shade, caliber, plant and location | Basic | Built | Inventory, Stock by Shade |
| INV-03 | Give each production lot a number that shows date, line, shift and shade | Basic | Built | Inventory, Stock by Shade |
| INV-04 | Never mix shades, calibers or grades on one pallet | Basic | Partly built | A lot holds one shade, caliber and grade and labels follow the lot; there is no pallet record that blocks mixing |
| INV-05 | Print box and pallet labels with barcode, design, size, grade, shade, caliber, quantity and date | Basic | Built | Inventory, Stock by Shade |
| INV-06 | Move stock between plants and depots with goods-in-transit and shortage recording | Basic | Standard Odoo | Transfer through a transit location |
| INV-07 | Record breakage by place, person, cause and value | Basic | Built | Inventory, Stock by Shade |
| INV-08 | Handle loose pieces from an opened box | Basic | Partly built | As a fraction of a box |
| INV-09 | Change shade, caliber or grade after re-checking, with approval and history | Intermediate | Built | Inventory, Stock by Shade |
| INV-10 | Count stock by area and approve differences by value | Basic | Partly built | Odoo counts; approval by value is built only for heaps |
| INV-11 | Set minimum and maximum levels for raw material, packing and spares | Basic | Standard Odoo | Reordering rules |
| INV-12 | Issue oldest material first, and warn before glaze, ink or chemicals expire | Basic | Partly built | Expiry is stored on the lot and oldest-first is standard; no automatic warning |
| INV-13 | Show stock older than 90, 180 and 365 days, and small leftover shades | Intermediate | Built | Inventory, Stock by Shade |
| INV-14 | Keep customer-owned or vendor-owned goods apart from ours | Intermediate | Standard Odoo | Owner on stock |
| INV-15 | Track pallets, bags and crates that must come back | Intermediate | Partly built | Through returnable gate passes; no balance per customer |
| INV-16 | Estimate clay heaps by volume and bulk density, then correct the book stock with approval | Intermediate | Built | Inventory, Stock by Shade |
| INV-17 | Trace backward from a box to its raw materials, and forward from a raw lot to its customers | Advanced | Built | Inventory, Stock by Shade |
| INV-18 | Suggest clearing leftover shades to buyers who accept small lots | Advanced | Partly built | Leftover filter and a buyer flag; no automatic suggestion |
| MFG-01 | Plan production from sales orders, minimum stock and monthly forecast | Basic | Built | Production |
| MFG-02 | Plan by line, kiln, size and shift, showing free and overloaded capacity | Basic | Built | Production |
| MFG-03 | Group the same size and temperature together, since each change loses time | Intermediate | Built | Production |
| MFG-04 | Keep recipes in versions with approval. Old orders keep the old recipe | Basic | Built | Production |
| MFG-05 | Hide the exact recipe from users who should not see it | Intermediate | Built | Production |
| MFG-06 | Adjust recipe weight for the moisture in today’s raw material | Intermediate | Built | Production |
| MFG-07 | Record input, good output, breakage and rejection at each stage and shift | Basic | Built | Production |
| MFG-08 | Record machine stoppage with start, end, reason and lost quantity | Basic | Built | Production |
| MFG-09 | Issue material to the production order, and return what is unused | Basic | Standard Odoo | Components on the production order |
| MFG-10 | Reuse unfired waste in the body mix, and sell or grind fired waste | Basic | Built | Production |
| MFG-11 | Compare actual with standard use of material, gas, power and labour | Intermediate | Built | Production |
| MFG-12 | Record supervisor, operator and contract team by shift | Basic | Built | Production |
| MFG-13 | Keep kiln temperature settings by product and record actual readings | Intermediate | Built | Production |
| MFG-14 | Send repairable pieces for re-firing, and count first-time and re-fired output separately | Basic | Built | Production |
| MFG-15 | Run a trial or sample batch without mixing it with sale stock | Intermediate | Built | Production |
| MFG-16 | Hand over shift notes, pending work and problems to the next shift | Intermediate | Built | Production |
| MFG-17 | Show machine availability, speed and quality as one efficiency figure (OEE) | Advanced | Built | Production |
| TIL-01 | Record each mill charge: materials, water, chemicals, grinding hours, density, viscosity and residue | Basic | Built | ceramic_tiles |
| TIL-02 | Keep slurry stock by tank with volume, density and dry weight | Intermediate | Built | ceramic_tiles |
| TIL-03 | Record spray dryer output, powder moisture, grain size and fuel used | Basic | Built | ceramic_tiles |
| TIL-04 | Track powder by silo and resting hours before pressing | Intermediate | Built | ceramic_tiles |
| TIL-05 | Record press output, pressure, thickness, weight, die used and rejection | Basic | Built | ceramic_tiles |
| TIL-06 | Record dryer output, moisture and cracks | Basic | Built | ceramic_tiles |
| TIL-07 | Record engobe and glaze weight per m², density and flow time | Basic | Built | ceramic_tiles |
| TIL-08 | Link digital print file, version, printer profile and ink use to the design | Intermediate | Built | ceramic_tiles |
| TIL-09 | Record kiln entry, exit, cycle time, temperature zones, gas and breakage | Basic | Built | ceramic_tiles |
| TIL-10 | Record sizing, squaring, polishing and nano coating with abrasive use | Basic | Built | ceramic_tiles |
| TIL-11 | Enter sorting result by grade, shade, caliber and defect, and create stock lots from it | Basic | Built | ceramic_tiles |
| TIL-12 | Compare new shade with the approved master tile before packing | Basic | Built | ceramic_tiles |
| TIL-13 | Show tiles entering the kiln against saleable tiles for each lot | Basic | Built | ceramic_tiles |
| TIL-14 | Support large slabs, 20 mm tiles, mosaics and cut or grooved step tiles | Advanced | Built | ceramic_tiles |
| SAN-01 | Make master, case and working moulds, each with its own number | Basic | Built | ceramic_sanitaryware |
| SAN-02 | Count casts per mould and warn before its life ends | Basic | Built | ceramic_sanitaryware |
| SAN-03 | Record slip density, viscosity, temperature and casting time | Basic | Built | ceramic_sanitaryware |
| SAN-04 | Record casting by bench, shift, worker and mould | Basic | Built | ceramic_sanitaryware |
| SAN-05 | Record demoulding, finishing, white-ware drying and inspection loss | Basic | Built | ceramic_sanitaryware |
| SAN-06 | Record glaze type, spray weight and operator | Basic | Built | ceramic_sanitaryware |
| SAN-07 | Load kiln cars and record car number, position, entry and exit | Intermediate | Built | ceramic_sanitaryware |
| SAN-08 | Test flushing, leakage, warping, water absorption and glaze cracks | Basic | Built | ceramic_sanitaryware |
| SAN-09 | Sort as good, re-fire, lower grade or broken | Basic | Built | ceramic_sanitaryware |
| SAN-10 | Give each good piece a serial number or date code | Intermediate | Built | ceramic_sanitaryware |
| SAN-11 | Match body, cistern and seat, then pack with fittings and manual | Basic | Built | ceramic_sanitaryware |
| SAN-12 | Pay casters and glazers by accepted pieces | Intermediate | Built | ceramic_sanitaryware |
| BRK-01 | Record clay digging, ageing, mixing and tempering | Basic | Built | ceramic_brick |
| BRK-02 | Record extruded, hand-moulded or pressed bricks by shift | Basic | Built | ceramic_brick |
| BRK-03 | Track drying by yard row or dryer car, including rain damage | Basic | Built | ceramic_brick |
| BRK-04 | Track kiln chambers with loading, firing, cooling and unloading dates | Basic | Built | ceramic_brick |
| BRK-05 | Record coal, gas, biomass or petcoke use per 1,000 bricks | Basic | Built | ceramic_brick |
| BRK-06 | Sort by class: first, second, over-burnt, under-burnt and broken | Basic | Built | ceramic_brick |
| BRK-07 | Test strength, water absorption, salt deposit, size and sound | Basic | Built | ceramic_brick |
| BRK-08 | For refractories, record alumina and iron content, density, porosity and heat resistance | Intermediate | Built | ceramic_brick |
| BRK-09 | Sell castables and mortar with batch, expiry and test certificate | Intermediate | Built | ceramic_brick |
| BRK-10 | Pay moulding, loading and stacking teams per 1,000 | Intermediate | Built | ceramic_brick |
| STN-01 | Receive each block with number, size, weight, quarry, colour, cracks and photo | Basic | Built | ceramic_stone |
| STN-02 | Record gross and usable measure separately | Basic | Built | ceramic_stone |
| STN-03 | Record cutting: block used, blade, hours, slabs made and waste | Basic | Built | ceramic_stone |
| STN-04 | Give every slab its own number, size, thickness, finish, grade and photo | Basic | Built | ceramic_stone |
| STN-05 | Keep slabs of one block together as a bundle in cutting order | Basic | Built | ceramic_stone |
| STN-06 | Record resin, netting, polishing, honing, flaming and leather finish | Basic | Built | ceramic_stone |
| STN-07 | Cut to a customer’s size list, and return usable leftovers to stock | Intermediate | Built | ceramic_stone |
| STN-08 | Hold selected slabs for a customer with an expiry date | Basic | Built | ceramic_stone |
| STN-09 | Show slab yield per m³ or tonne and profit per block | Intermediate | Built | ceramic_stone |
| STN-10 | Track blades, polishing heads, resin and slurry disposal | Intermediate | Built | ceramic_stone |
| TEC-01 | Record customer drawing, revision, tolerance and approval | Basic | Built | ceramic_technical |
| TEC-02 | Quote from material, tooling, process time and expected yield | Intermediate | Built | ceramic_technical |
| TEC-03 | Trace powder supplier lot, purity and particle size | Basic | Built | ceramic_technical |
| TEC-04 | Support dry press, isostatic press, injection, extrusion and tape casting | Basic | Built | ceramic_technical |
| TEC-05 | Calculate the unfired size from the shrinkage percentage | Intermediate | Built | ceramic_technical |
| TEC-06 | Record binder removal and sintering program, atmosphere and furnace load | Basic | Built | ceramic_technical |
| TEC-07 | Record grinding, lapping, metal coating and joining | Basic | Built | ceramic_technical |
| TEC-08 | Measure size, density, hardness, strength and electrical properties | Basic | Built | ceramic_technical |
| TEC-09 | Get first-piece approval before bulk production | Intermediate | Built | ceramic_technical |
| TEC-10 | Issue a batch test certificate with full traceability | Basic | Built | ceramic_technical |
| RAW-01 | Record mine, lease, royalty pass, truck and heap number | Basic | Built | ceramic_raw_material |
| RAW-02 | Record crushing, washing, drying, grinding, magnetic cleaning and bagging | Basic | Built | ceramic_raw_material |
| RAW-03 | Test whiteness, iron, alumina, silica, residue and moisture by lot | Basic | Built | ceramic_raw_material |
| RAW-04 | Blend several lots to reach a target analysis | Advanced | Built | ceramic_raw_material |
| RAW-05 | Make frit, glaze, stain and ink by batch with controlled recipe | Basic | Built | ceramic_raw_material |
| RAW-06 | Supply with test certificate and safety data sheet | Basic | Built | ceramic_raw_material |
| MCH-01 | Quote a machine or full line with options, exclusions and technical sheet | Basic | Built | ceramic_machinery |
| MCH-02 | Collect payment by stage: advance, before dispatch, installation and final | Basic | Built | ceramic_machinery |
| MCH-03 | Track design, purchase, assembly, testing and dispatch as one project | Intermediate | Built | ceramic_machinery |
| MCH-04 | Record serial numbers, installation report, trial result and customer sign-off | Basic | Built | ceramic_machinery |
| MCH-05 | Track warranty, free service visits and yearly service contracts | Basic | Built | ceramic_machinery |
| MCH-06 | Sell spares by machine model and serial number | Basic | Partly built | Spares list by model; serial number is on the machine order |
| MCH-07 | Record service visits, parts used, travel and charges | Intermediate | Built | ceramic_machinery |
| QUA-01 | Create test plans by product, stage and frequency, with minimum and maximum values | Basic | Built | Quality |
| QUA-02 | Check at receipt, during production, after firing, before dispatch and on return | Basic | Built | Quality |
| QUA-03 | Hold failed material so it cannot be used or sold | Basic | Built | Quality |
| QUA-04 | Let an authorised person accept with deviation, giving a reason and limit | Intermediate | Built | Quality |
| QUA-05 | Keep a defect list with cause and stage: crack, pinhole, black spot, warpage, chipped edge, glaze crawl, shade variation | Basic | Built | Quality |
| QUA-06 | Test tiles for size, flatness, water absorption, breaking strength, scratch, wear, chemical and stain resistance, and slip | Basic | Built | Quality |
| QUA-07 | Print a certificate for customer or lot | Basic | Built | Quality |
| QUA-08 | Store master shade tile with location, approval and expiry | Intermediate | Built | Quality |
| QUA-09 | Track instrument calibration and stop use after the due date | Intermediate | Built | Quality |
| QUA-10 | Record failure cause, corrective action, owner and due date | Intermediate | Built | Quality |
| QUA-11 | Keep outside lab reports and BIS licence details with expiry reminders | Intermediate | Built | Quality |
| QUA-12 | Show trends of moisture, density and shrinkage before they cross limits | Advanced | Built | Quality |
| TOL-01 | Keep a record of each mould, press die, punch, cutting blade, polishing head and kiln roller | Basic | Built | Tools and Maintenance |
| TOL-02 | Count use from production automatically, and show remaining life | Intermediate | Built | Tools and Maintenance |
| TOL-03 | Warn at a set percentage of life, and block use after the limit unless approved | Intermediate | Built | Tools and Maintenance |
| TOL-04 | Record repair, re-coating, cost and location | Basic | Built | Tools and Maintenance |
| TOL-05 | Show tool cost per m² or piece | Advanced | Built | Tools and Maintenance |
| MNT-01 | List machines with plant, line, maker, serial number, warranty and documents | Basic | Standard Odoo | Equipment |
| MNT-02 | Raise a breakdown with priority, photo and downtime | Basic | Standard Odoo | Maintenance request |
| MNT-03 | Plan maintenance by days, running hours or production quantity | Basic | Built | Tools and Maintenance, Maintenance app |
| MNT-04 | Issue spares to a job and record its full cost | Basic | Partly built | Parts through repair or stock moves; no single job cost sheet |
| MNT-05 | Plan yearly kiln shutdown with tasks, vendors and spares | Intermediate | Partly built | As a project or planned maintenance |
| MNT-06 | Show repeat failures, repair time and time between failures | Advanced | Standard Odoo | Equipment statistics |
| ENG-01 | Enter daily gas, propane, coal, diesel, power and water meter readings | Basic | Built | Meters, Fuel Rates, Incidents |
| ENG-02 | Divide usage by department, kiln, line and product using a fair rule | Intermediate | Partly built | Meters by line, kiln and segment; no automatic sharing of common meters |
| ENG-03 | Show gas per m², kg fired, piece and 1,000 bricks | Basic | Built | Meters, Fuel Rates, Incidents |
| ENG-04 | Keep fuel prices by date, and estimate the effect of a price change on product cost | Advanced | Built | Meters, Fuel Rates, Incidents |
| ENG-05 | Compare our meter with the supplier’s bill | Intermediate | Built | Meters, Fuel Rates, Incidents |
| ENG-06 | Record solar and generator power separately | Intermediate | Built | Meters, Fuel Rates, Incidents |
| ENG-07 | Record water reused, sludge, fired waste and emissions checks | Intermediate | Built | Meters, Fuel Rates, Incidents |
| ENG-08 | Record accidents, near misses, work permits, safety gear and dust checks | Basic | Built | Meters, Fuel Rates, Incidents |
| ENG-09 | Estimate carbon emissions per m² for export buyers | Advanced | Built | Meters, Fuel Rates, Incidents |
| DSP-01 | Plan loads by truck capacity, route, customer and weight | Basic | Partly built | Weight checked against truck capacity; no route planning screen |
| DSP-02 | Give a pick list with exact lot, shade, caliber, pallet and location | Basic | Built | Gate Passes |
| DSP-03 | Check vehicle, driver, transporter and empty weight at the gate | Basic | Built | Gate Passes |
| DSP-04 | Compare calculated and actual loaded weight before gate-out | Intermediate | Built | Gate Passes |
| DSP-05 | Stop gate-out without invoice, approval and, where required, an e-way bill | Basic | Built | Gate Passes |
| DSP-06 | Print challan, packing list, loading slip and gate pass | Basic | Built | Gate Passes |
| DSP-07 | Record loading team and pay by box, pallet or tonne | Intermediate | Partly built | Team and boxes recorded; paid through a contractor bill by quantity |
| DSP-08 | Record delivery proof, shortage and transit breakage | Basic | Built | Gate Passes |
| DSP-09 | Claim breakage from transporter or insurance, and follow it to closure | Intermediate | Built | Gate Passes |
| DSP-10 | Check freight bills against agreed rates | Intermediate | Partly built | Agreed and billed freight side by side; no automatic hold |
| DSP-11 | Track gate entry for visitors, material and returnable items | Basic | Built | Gate Passes |
| SRV-01 | Record complaint with invoice, lot, photos, quantity and site address | Basic | Built | Quality > Complaints |
| SRV-02 | Show production, quality and dispatch history of the lot at once | Intermediate | Built | Quality > Complaints |
| SRV-03 | Record site visit, whether tiles were already laid, and technical opinion | Basic | Built | Quality > Complaints |
| SRV-04 | Approve replacement, credit, refund or rejection by value | Basic | Built | Quality > Complaints |
| SRV-05 | Link the complaint to a defect, cause and correction | Intermediate | Built | Quality > Complaints |
| SRV-06 | Report complaint cost by dealer, design, lot and cause | Advanced | Built | Quality > Complaints |
| ACC-01 | Post customer invoices, vendor bills, receipts, payments, credit and debit notes | Basic | Standard Odoo | Invoicing |
| ACC-02 | Apply GST by product, state, export and special scheme | Basic | Standard Odoo | Indian GST taxes and fiscal positions |
| ACC-03 | Create e-invoice and e-way bill from the invoice or delivery | Basic | Standard Odoo | Indian e-invoice and e-way bill. Needs your own GST portal credentials |
| ACC-04 | Show dealer outstanding by due date, salesperson and territory | Basic | Standard Odoo | Aged receivable; salesperson and territory by grouping |
| ACC-05 | Record post-dated cheques, returns and charges | Intermediate | Built | Accounting |
| ACC-06 | Deduct TDS on transport, contractors, commission, rent and purchase | Basic | Standard Odoo | Indian TDS taxes |
| ACC-07 | Send customer statements and payment reminders | Basic | Enterprise app | Payment follow-up |
| ACC-08 | Separate income and cost by plant, segment, line and project | Intermediate | Standard Odoo | Analytic accounts |
| ACC-09 | Post stock value and production cost so books match inventory | Basic | Built | Accounting |
| ACC-10 | Keep fixed assets with depreciation for kilns, presses and moulds | Intermediate | Enterprise app | Assets |
| ACC-11 | Track bank limits, loans and stock statements for the bank | Intermediate | Not built | No loan register or bank stock statement |
| ACC-12 | Compare budget with actual by department | Advanced | Enterprise app | Budgets |
| ACC-13 | Show expected cash for the next 13 weeks | Advanced | Not built | Dashboard shows cash, dues and cheques; no 13-week forecast |
| CST-01 | Calculate standard cost from material, glaze, ink, fuel, power, labour, tools, packing and overhead | Basic | Built | Production > Cost Sheets |
| CST-02 | Calculate actual cost per production lot | Basic | Built | Production > Cost Sheets |
| CST-03 | Share joint cost across grades by selling value, so Commercial grade does not carry Premium cost | Intermediate | Built | Production > Cost Sheets |
| CST-04 | Separate normal loss from abnormal loss | Intermediate | Built | Production > Cost Sheets |
| CST-05 | Show cost per m², piece, tonne, 1,000 bricks and slab | Basic | Built | Production > Cost Sheets |
| CST-06 | Explain the difference between standard and actual: price, usage, yield, fuel and labour | Advanced | Built | Production > Cost Sheets |
| CST-07 | Test “what if” prices for gas, clay, yield and exchange rate | Advanced | Partly built | Fuel, material and yield; not exchange rate |
| CST-08 | Show profit by design, size, dealer, region, order and container | Advanced | Standard Odoo | Margin analysis on sales, plus built profit per container and block |
| HRM-01 | Keep employee details, documents, bank, PF, ESI and emergency contact | Basic | Standard Odoo | Employees |
| HRM-02 | Keep staff, workers, contract labour, apprentices and drivers apart | Basic | Built | ceramic_payroll |
| HRM-03 | Manage recruitment, appointment letter, joining, transfer and exit | Basic | Standard Odoo | Recruitment; the appointment letter is built |
| HRM-04 | Make rotating shift rosters by department and line | Basic | Built | ceramic_payroll |
| HRM-05 | Import attendance from devices, and correct missed punches with approval | Basic | Built | ceramic_payroll |
| HRM-06 | Manage leave, weekly off, holiday, compensatory off and yearly shutdown | Basic | Standard Odoo | Time Off |
| HRM-07 | Record contractor, licence, expiry, worker count and daily attendance | Basic | Built | ceramic_payroll |
| HRM-08 | Record skill, training, medical test and safety induction | Intermediate | Built | ceramic_payroll |
| HRM-09 | Issue and recover safety shoes, masks, uniform and tools | Basic | Built | ceramic_payroll |
| HRM-10 | Manage canteen, hostel, transport and their deductions | Intermediate | Partly built | Deductions only |
| HRM-11 | Record warnings, awards and yearly reviews | Intermediate | Built | ceramic_payroll |
| PAY-01 | Set salary by month, day, hour or piece rate | Basic | Built | ceramic_payroll |
| PAY-02 | Set basic, dearness allowance, house rent, travel, incentive and deductions | Basic | Built | ceramic_payroll |
| PAY-03 | Calculate the 50% wage rule for PF and gratuity | Basic | Built | ceramic_payroll |
| PAY-04 | Calculate PF, ESI, professional tax and TDS using dated rates | Basic | Built | ceramic_payroll |
| PAY-05 | Calculate approved overtime, night allowance and attendance bonus | Basic | Built | ceramic_payroll |
| PAY-06 | Bring piece-rate earnings from accepted production | Intermediate | Built | ceramic_payroll |
| PAY-07 | Make up pay to the minimum wage when piece earnings are too low | Intermediate | Built | ceramic_payroll |
| PAY-08 | Give loans and advances, and recover them in instalments | Basic | Built | ceramic_payroll |
| PAY-09 | Calculate contractor bills from attendance or quantity, and check PF and ESI proof before payment | Intermediate | Built | ceramic_payroll |
| PAY-10 | Review, approve and lock payroll, then print or email payslips | Basic | Built | ceramic_payroll |
| PAY-11 | Prepare bank transfer file and accounting entry | Basic | Built | ceramic_payroll |
| PAY-12 | Calculate yearly bonus, leave payment, gratuity and final settlement | Intermediate | Built | ceramic_payroll |
| PAY-13 | Divide labour cost by plant, line and product | Advanced | Built | ceramic_payroll |
| DSH-01 | Give the owner one screen for sales, collection, production, stock, yield, fuel and cash | Basic | Built | Dashboard |
| DSH-02 | Give each department its own dashboard with today, month and year views | Basic | Built | Dashboard |
| DSH-03 | Open the actual records by clicking a figure | Intermediate | Built | Dashboard |
| DSH-04 | Filter by company, plant, segment, size, grade and date | Basic | Partly built | Company, plant, segment and date; size and grade by opening the records |
| DSH-05 | Export lists to Excel and print documents as PDF | Basic | Standard Odoo | Export to Excel and PDF printing |
| DSH-06 | Email a daily production and sales summary to managers | Intermediate | Built | Scheduled action, switched off until you enable it |
| DSH-07 | Send alerts for low yield, high gas use, credit limit, low stock and expiring licences | Intermediate | Partly built | Tasks for low yield, approvals and expiring licences. The others show as red figures on the dashboard |
| SYS-01 | Give each user only the menus, records and buttons needed for the job | Basic | Built | User groups, settings |
| SYS-02 | Limit a user to their company and plant | Basic | Partly built | Company is enforced; plant is a filter only |
| SYS-03 | Hide cost, margin, salary and recipe from unauthorised users | Basic | Partly built | Hidden on all ceramic screens. The cost field on the standard product form follows Odoo rules |
| SYS-04 | Keep who changed what and when for price, credit, recipe, shade, grade and salary | Basic | Built | User groups, settings |
| SYS-05 | Stop deletion of confirmed records. Use cancel or reversal | Basic | Built | User groups, settings |
| SYS-06 | Install with demo data for every process, and also install clean without it | Basic | Built | User groups, settings |
| SYS-07 | Use simple screens on a tablet at the press, kiln, sorting line and gate | Intermediate | Partly built | Standard Odoo responsive screens; no special touch screens |
| SYS-08 | Import opening stock, products, customers and balances from Excel | Basic | Standard Odoo | Import on every list |
| SYS-09 | Import sorting line, weighbridge and attendance files | Intermediate | Partly built | Attendance file import is built; sorting and weighbridge files use the standard list import |
| SYS-10 | Offer a documented API for machines, website and other software | Advanced | Standard Odoo | Odoo external API |
| SYS-11 | Stay quick with 5,000 products, 100,000 lots and 100 users | Intermediate | Not built | Not tested with this volume |
| SYS-12 | Upgrade without changing Odoo’s original code | Basic | Built | User groups, settings |
