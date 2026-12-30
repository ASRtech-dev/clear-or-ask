"""The invented suppliers and what they sell. The buyer is invented too."""
from __future__ import annotations

BUYER = {"name": "Kiezgrund Bürobetrieb GmbH", "street": "Musterzeile 14", "city": "10999 Berlin"}

# name, short code, street, city, country, design (5 and 6 only appear in the measuring group), what it sells, invoice number pattern
SUPPLIERS = [
    ("Brandtwerth Bürotechnik GmbH", "BW", "Lindenhof 8", "30159 Hannover", "DE", 1, "office", "RE-2026-{n:05}"),
    ("Oderfalk Elektro GmbH", "OF", "Am Speicher 21", "15230 Frankfurt (Oder)", "DE", 1, "electric", "26{n:06}"),
    ("Quellmark Reinigungsbedarf GmbH", "QM", "Seifengasse 3", "04109 Leipzig", "DE", 1, "cleaning", "R{n:05}/26"),
    ("Nordhain Verpackungen GmbH", "NV", "Kaistraße 77", "24103 Kiel", "DE", 2, "packing", "NV-{n:06}"),
    ("Havelstern Lichttechnik GmbH", "HL", "Glühweg 5", "14467 Potsdam", "DE", 2, "electric", "2026-{n:04}"),
    ("Zinnkamp Möbelwerk GmbH", "ZM", "Tischlerring 40", "33602 Bielefeld", "DE", 2, "furniture", "ZM26-{n:04}"),
    ("Rabenfurt Werkzeuge GmbH", "RF", "Hammerstraße 12", "42103 Wuppertal", "DE", 3, "tools", "RG {n:06}"),
    ("Morgensund Kaffee GmbH", "MS", "Röstplatz 1", "20457 Hamburg", "DE", 3, "kitchen", "MS-26-{n:05}"),
    ("Uhlengrat Sicherheitstechnik GmbH", "US", "Torweg 19", "90402 Nürnberg", "DE", 3, "tools", "U{n:07}"),
    ("Tillbrook & Sohn KG", "TS", "Alte Mühle 2", "99084 Erfurt", "DE", 4, "cleaning", "{n:04}/2026"),
    ("Eschwinkel Klima GmbH", "EK", "Nordring 63", "44135 Dortmund", "DE", 4, "electric", "EK-{n:05}"),
    ("Lüttkenau Papierhandel GmbH", "LP", "Bogenallee 30", "28195 Bremen", "DE", 5, "office", "LP{n:06}"),
    ("Kranzmoor Logistikbedarf GmbH", "KM", "Rampe 9", "18055 Rostock", "DE", 5, "packing", "AR-{n:05}-26"),
    ("Wellingdorn Textil GmbH", "WT", "Webergasse 17", "09111 Chemnitz", "DE", 6, "textile", "W-{n:06}"),
    ("Birkenloh Objektmöbel GmbH", "BO", "Sägewerk 4", "32756 Detmold", "DE", 6, "furniture", "26-RE-{n:04}"),
    ("Vandermeul Kantoor B.V.", "VK", "Papierkade 11", "3011 Rotterdam", "NL", 1, "office", "VK26{n:05}"),
    ("Skovbrink Lighting ApS", "SB", "Lygtevej 6", "8000 Aarhus", "DK", 1, "electric", "{n:06}"),
    ("Ballycorran Tools Ltd", "BC", "Unit 4, Forge Lane", "Cork", "IE", 2, "tools", "INV-{n:05}"),
    ("Ateliers Morvanne SARL", "AM", "18 rue du Rabot", "69002 Lyon", "FR", 2, "furniture", "F-2026-{n:04}"),
    ("Wierzbanek Pack Sp. z o.o.", "WP", "ul. Kartonowa 25", "61-001 Poznan", "PL", 3, "packing", "FV/{n:04}/2026"),
    ("Lumevanti S.r.l.", "LV", "Via del Filo 9", "20121 Milano", "IT", 4, "electric", "{n:04}/E"),
    ("Hradovka Kitchen s.r.o.", "HK", "Hrnkova 14", "602 00 Brno", "CZ", 4, "kitchen", "HK{n:07}"),
    ("Norrfjell Textil AB", "NT", "Vävargatan 3", "411 03 Göteborg", "SE", 5, "textile", "NT-{n:06}"),
    ("Talleres Montenube S.L.", "TM", "Calle Yunque 27", "46001 Valencia", "ES", 6, "tools", "A26-{n:05}"),
]

# Not in the ERP. The first two look like a supplier the company knows.
STRANGERS = [
    ("Brandtwerth Bürotechnik Service GmbH", "BT", "Postfach 1180", "30159 Hannover", "DE", 0, "office", "RE-2026-{n:05}"),
    ("Ballycorran Tools Trading Ltd", "BD", "PO Box 212", "Dublin", "IE", 0, "tools", "INV-{n:05}"),
    ("Sandhorn Gebäudebedarf GmbH", "SH", "Kalkweg 31", "50667 Köln", "DE", 0, "cleaning", "SG{n:05}"),
    ("Kestrelmoor Supplies Ltd", "KS", "2 Harbour Row", "Galway", "IE", 0, "office", "KS/{n:05}"),
    ("Pfeilstett Druckbedarf GmbH", "PD", "Farbhof 6", "70173 Stuttgart", "DE", 0, "office", "PD-{n:05}"),
    ("Tulpwijk Pack B.V.", "TP", "Dozenplein 8", "3511 Utrecht", "NL", 0, "packing", "TP26-{n:04}"),
    ("Grauweiler Arbeitsschutz GmbH", "GA", "Helmstraße 50", "45127 Essen", "DE", 0, "textile", "{n:06}-26"),
    ("Ombrelune Mobilier SAS", "OM", "7 quai des Planches", "33000 Bordeaux", "FR", 0, "furniture", "OM{n:06}"),
]

# German name, English name, usual price in cents
GOODS = {
    "office": [("Kopierpapier A4, 80 g, 500 Blatt", "Copy paper A4, 80 g, 500 sheets", 489), ("Ordner breit, blau", "Lever arch file, wide, blue", 279),
               ("Kugelschreiber schwarz, 50er-Pack", "Ballpoint pens black, pack of 50", 1295), ("Tonerkartusche schwarz", "Toner cartridge black", 7490),
               ("Haftnotizen 76 x 76 mm, 12er-Pack", "Sticky notes 76 x 76 mm, pack of 12", 845), ("Versandtaschen C4, 250 Stück", "Envelopes C4, box of 250", 2630),
               ("Locher bis 40 Blatt", "Hole punch, 40 sheets", 1875), ("Whiteboard-Marker, 4 Farben", "Whiteboard markers, 4 colours", 560)],
    "electric": [("LED-Panel 60 x 60 cm, 36 W", "LED panel 60 x 60 cm, 36 W", 4350), ("Steckdosenleiste 6-fach", "Power strip, 6 sockets", 1690),
                 ("Netzwerkkabel Cat 6, 10 m", "Network cable Cat 6, 10 m", 1140), ("Deckenventilator 120 cm", "Ceiling fan 120 cm", 13900),
                 ("Schreibtischlampe dimmbar", "Desk lamp, dimmable", 3980), ("Bewegungsmelder 180 Grad", "Motion sensor 180 degrees", 2460),
                 ("Kabelkanal 2 m, weiß", "Cable duct 2 m, white", 735), ("USB-C-Netzteil 65 W", "USB-C power supply 65 W", 3120)],
    "cleaning": [("Allzweckreiniger 10 l", "All-purpose cleaner 10 l", 2190), ("Papierhandtücher, 3.000 Blatt", "Paper towels, 3,000 sheets", 3275),
                 ("Müllsäcke 120 l, 250 Stück", "Bin bags 120 l, box of 250", 2840), ("Flüssigseife 5 l", "Liquid soap 5 l", 1160),
                 ("Mikrofasertücher, 20er-Pack", "Microfibre cloths, pack of 20", 1525), ("Wischmopp mit Stiel", "Mop with handle", 2370),
                 ("Glasreiniger 1 l", "Glass cleaner 1 l", 395), ("Einweghandschuhe Gr. L, 100 Stück", "Disposable gloves size L, box of 100", 980)],
    "packing": [("Versandkarton 400 x 300 x 200 mm", "Shipping box 400 x 300 x 200 mm", 118), ("Packband braun, 66 m", "Packing tape brown, 66 m", 215),
                ("Luftpolsterfolie 50 m", "Bubble wrap 50 m", 1890), ("Stretchfolie 500 mm", "Stretch film 500 mm", 1045),
                ("Etiketten 100 x 150 mm, 500 Stück", "Labels 100 x 150 mm, roll of 500", 1360), ("Palettenrahmen, faltbar", "Pallet collar, folding", 1975),
                ("Füllpapier 10 kg", "Filling paper 10 kg", 2255), ("Kantenschutz 1 m", "Edge protector 1 m", 88)],
    "furniture": [("Bürostuhl Modell Alva", "Office chair Alva", 18900), ("Schreibtisch 160 x 80 cm", "Desk 160 x 80 cm", 27400),
                  ("Rollcontainer, 3 Schubladen", "Pedestal, 3 drawers", 14250), ("Aktenschrank 5 Fächer", "Filing cabinet, 5 shelves", 21600),
                  ("Monitorarm einfach", "Monitor arm, single", 6480), ("Besucherstuhl stapelbar", "Visitor chair, stackable", 7950),
                  ("Trennwand 120 x 140 cm", "Screen divider 120 x 140 cm", 11300), ("Garderobenständer", "Coat stand", 5290)],
    "tools": [("Akkuschrauber 18 V", "Cordless drill 18 V", 12900), ("Bit-Set, 32-teilig", "Bit set, 32 pieces", 1845),
              ("Stehleiter, 6 Stufen", "Step ladder, 6 steps", 8760), ("Vorhängeschloss 50 mm", "Padlock 50 mm", 1420),
              ("Rauchmelder, 10 Jahre", "Smoke detector, 10 years", 2380), ("Feuerlöscher 6 l", "Fire extinguisher 6 l", 6950),
              ("Werkzeugkoffer leer", "Tool case, empty", 3995), ("Maßband 5 m", "Tape measure 5 m", 765)],
    "kitchen": [("Kaffeebohnen Hausröstung, 1 kg", "Coffee beans, house blend, 1 kg", 1580), ("Kaffeebecher 300 ml, 6er-Pack", "Mugs 300 ml, pack of 6", 2140),
                ("Teesortiment, 100 Beutel", "Tea selection, 100 bags", 1235), ("Wasserkocher 1,7 l", "Kettle 1.7 l", 3690),
                ("Entkalker 5 l", "Descaler 5 l", 1975), ("Milchkanne Edelstahl", "Milk jug, stainless steel", 1790),
                ("Filterpapier Gr. 4, 1.000 Stück", "Filter paper size 4, box of 1,000", 1450), ("Servierwagen", "Serving trolley", 11900)],
    "textile": [("Warnweste Gr. XL", "High-visibility vest size XL", 645), ("Arbeitshandschuhe, 12 Paar", "Work gloves, 12 pairs", 2280),
                ("Softshelljacke, schwarz", "Softshell jacket, black", 5490), ("Poloshirt, blau", "Polo shirt, blue", 1860),
                ("Fußmatte 120 x 180 cm", "Entrance mat 120 x 180 cm", 8420), ("Vorhang 140 x 250 cm", "Curtain 140 x 250 cm", 6730),
                ("Handtuch 50 x 100 cm", "Towel 50 x 100 cm", 790), ("Sicherheitsschuhe S3", "Safety shoes S3", 7650)],
}
