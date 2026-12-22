# Checkliste: Schaltzeichen nach DIN EN 60617

A checklist for building OhmPlan's symbol libraries by hand: go through each line, compare it
with your book, draw it, and tick it.

**Read this first**

- This is not the whole standard. DIN EN 60617 (IEC 60617) is a database of well over a
  thousand symbols, many for telecommunications, radio and electronics that you will never
  draw. This list covers what is used in house installation plans and circuit diagrams
  (Installationspläne, Stromlaufpläne), plus the common general components and the basics of
  the other parts, so you can decide what to skip.
- The names come from memory, not from the standard itself. Your book is the reference: if
  a name or a symbol differs there, the book wins.
- `[x]` = already in your libraries (21 December 2026). Names in *italics* are how your
  library names the symbol, where that differs from the list.

---

## Teil 2: Allgemeine Kennzeichen

These are mostly small marks combined with other symbols. Draw them only if you want them as
building blocks.

### Stromarten und Spannungen
- [ ] Gleichstrom
- [ ] Wechselstrom
- [ ] Wechselstrom mit Frequenzangabe (z. B. 50 Hz)
- [ ] Drehstrom (3/N ~ 400/230 V 50 Hz)
- [ ] Allstrom (Gleich- oder Wechselstrom)
- [ ] Pluspol
- [ ] Minuspol
- [ ] Neutralleiter-Kennzeichen (N)

### Veränderbarkeit und Einstellbarkeit
- [ ] Veränderbarkeit, allgemein (Pfeil schräg durch)
- [ ] Veränderbarkeit, nichtlinear
- [ ] Einstellbarkeit, allgemein
- [ ] Stufenweise Veränderbarkeit
- [ ] Selbsttätige (inhärente) Veränderbarkeit

### Wirkungsrichtung und Energiefluss
- [ ] Energiefluss in einer Richtung
- [ ] Energiefluss in beiden Richtungen
- [ ] Wirkungsrichtung (Pfeil)

### Betätigungsarten (Antriebe)
- [ ] Handbetätigung, allgemein
- [ ] Betätigung durch Drücken
- [ ] Betätigung durch Ziehen
- [ ] Betätigung durch Drehen
- [ ] Betätigung durch Kippen
- [ ] Betätigung durch Fuß (Fußschalter)
- [ ] Betätigung durch Schlüssel
- [ ] Betätigung durch Handrad
- [ ] Betätigung durch Pilzdrucktaster (Not-Aus)
- [ ] Betätigung durch Annäherung
- [ ] Betätigung durch Berührung
- [ ] Betätigung durch Rolle / Nocken (Positionsschalter)
- [ ] Elektromagnetischer Antrieb
- [ ] Thermischer Antrieb (Bimetall)
- [ ] Motorantrieb
- [ ] Pneumatischer / hydraulischer Antrieb
- [ ] Betätigung durch Flüssigkeitsstand (Schwimmer)
- [ ] Betätigung durch Druck
- [ ] Betätigung durch Temperatur
- [ ] Mechanische Wirkverbindung (gestrichelt)
- [ ] Rastung, Verklinkung
- [ ] Verzögerung (Fallschirm-Kennzeichen)
- [ ] Selbsttätiger Rückgang

---

## Teil 3: Leiter und Verbindungen

### Leiter
- [ ] Leiter, allgemein
- [ ] Leitung mit Angabe der Leiterzahl (Schrägstriche)
- [ ] Leitung mit Angabe der Leiterzahl (Zahl)
- [ ] Bewegliche Leitung
- [ ] Geschirmte Leitung
- [ ] Verdrillte Leitung
- [ ] Koaxialkabel
- [ ] Neutralleiter (N)
- [ ] Schutzleiter (PE)
- [x] PEN-Leiter
- [ ] Leitung L, N, PE (Kennzeichnung)
- [ ] Leitung L1, L2, L3, N, PE (Kennzeichnung)

### Verbindungen
- [ ] Verbindung (Abzweig, Punkt)
- [ ] Abzweig ohne Punkt (T-Verbindung)
- [ ] Doppelabzweig
- [ ] Kreuzung ohne Verbindung
- [ ] Klemme (Anschlussstelle)
- [ ] Klemmleiste
- [ ] Trennstelle, Laschenverbindung
- [ ] Steckverbindung (Stecker und Buchse)
- [ ] Stecker
- [ ] Buchse
- [ ] Leitungsende, offen
- [ ] Leitungsende, isoliert

### Erde, Masse, Potentialausgleich
- [x] Erde
- [x] Schutzerde
- [ ] Fremdspannungsarme Erde (Funktionserde)
- [x] Masse, Gehäuse
- [x] Potentialausgleich

---

## Teil 4: Passive Bauelemente

### Widerstände
- [x] Widerstand, allgemein
- [x] Veränderbarer Widerstand
- [ ] Einstellbarer Widerstand
- [ ] Widerstand mit Schleifkontakt (Potentiometer)
- [ ] Widerstand mit festen Anzapfungen
- [x] Heizwiderstand (Heizelement)
- [ ] Spannungsabhängiger Widerstand (Varistor, VDR)
- [ ] Temperaturabhängiger Widerstand, NTC (Heißleiter)
- [ ] Temperaturabhängiger Widerstand, PTC (Kaltleiter)
- [x] Widerstand, lichtempfindlich (LDR, Fotowiderstand)
- [ ] Magnetfeldabhängiger Widerstand
- [ ] Nebenwiderstand (Shunt)
- [x] Scheinwiderstand (Impedanz)

### Kondensatoren
- [x] Kondensator, allgemein
- [x] Kondensator, gepolt; Elektrolytkondensator
- [x] Kondensator, veränderbar (Drehkondensator)
- [ ] Kondensator, einstellbar (Trimmer)
- [ ] Durchführungskondensator

### Spulen (Induktivitäten)
- [x] Spule (Induktivität), allgemein — *Spule*
- [x] Spule mit Magnetkern — *Spule mit Magneten*
- [x] Spule mit Luftspalt im Magnetkern — *Spule mit Luftspalt im Magneten*
- [ ] Spule, veränderbar
- [ ] Spule mit Anzapfungen
- [ ] Drossel

### Weitere
- [ ] Piezoelektrischer Kristall (Quarz)
- [ ] Permanentmagnet

---

## Teil 5: Halbleiter

### Dioden
- [x] Halbleiterdiode, allgemein
- [x] Z-Diode
- [x] Leuchtdiode (LED), allgemein
- [x] Diode, lichtempfindlich (Fotodiode)
- [ ] Kapazitätsdiode
- [x] Tunneldiode
- [x] Unitunneldiode (Backward-Diode)
- [ ] Schottky-Diode
- [ ] Zweirichtungs-Z-Diode (Suppressordiode)
- [ ] Brückengleichrichter (Diodenbrücke)

### Thyristoren
- [x] Diac (Zweirichtungsdiode)
- [ ] Thyristor (rückwärts sperrend, kathodenseitig gesteuert)
- [ ] Thyristor, anodenseitig gesteuert
- [ ] GTO-Thyristor (abschaltbar)
- [ ] Triac (Zweirichtungsthyristor)

### Transistoren
- [ ] Bipolartransistor, NPN
- [ ] Bipolartransistor, PNP
- [ ] Fototransistor
- [ ] Darlington-Transistor
- [ ] Sperrschicht-FET, N-Kanal
- [ ] Sperrschicht-FET, P-Kanal
- [ ] MOSFET, Anreicherungstyp, N-Kanal
- [ ] MOSFET, Anreicherungstyp, P-Kanal
- [ ] MOSFET, Verarmungstyp, N-Kanal
- [ ] MOSFET, Verarmungstyp, P-Kanal
- [ ] IGBT
- [ ] Unijunction-Transistor (UJT)

### Optoelektronik und Sensoren
- [x] Fotoelement, Fotozelle (Solarzelle)
- [ ] Optokoppler
- [ ] Hallgenerator (Hallsensor)

---

## Teil 6: Erzeugung und Umwandlung elektrischer Energie

### Spannungs- und Stromquellen
- [x] Ideale Spannungsquelle
- [x] Ideale Stromquelle
- [x] Primärzelle, Akkumulator (Zelle)
- [ ] Batterie aus mehreren Zellen
- [ ] Generator, allgemein (G im Kreis)
- [ ] Fotovoltaik-Generator (Solarmodul)

### Maschinen
- [ ] Motor, allgemein (M im Kreis)
- [ ] Gleichstrommotor
- [ ] Wechselstrommotor (Einphasen)
- [ ] Drehstrom-Asynchronmotor mit Käfigläufer
- [ ] Drehstrom-Asynchronmotor mit Schleifringläufer
- [ ] Drehstrommotor, Anschluss in Stern
- [ ] Drehstrommotor, Anschluss in Dreieck
- [ ] Synchronmaschine
- [ ] Generator, Wechselstrom / Drehstrom
- [ ] Linearmotor
- [ ] Schrittmotor

### Wicklungen und Schaltungen
- [ ] Wicklung, Sternschaltung
- [ ] Wicklung, Dreieckschaltung
- [ ] Wicklung, Sternschaltung mit herausgeführtem Sternpunkt

### Transformatoren und Wandler
- [ ] Transformator mit zwei Wicklungen
- [ ] Transformator mit drei Wicklungen
- [ ] Spartransformator
- [ ] Stelltransformator
- [ ] Trenntransformator
- [ ] Sicherheitstransformator
- [ ] Klingeltransformator
- [ ] Drehstromtransformator (z. B. Dyn5)
- [ ] Stromwandler
- [ ] Spannungswandler

### Umrichter
- [ ] Gleichrichter
- [ ] Wechselrichter
- [ ] Umrichter (Frequenzumrichter)
- [ ] Gleichstromumrichter (DC/DC-Wandler)
- [ ] Netzgerät, Netzteil

---

## Teil 7: Schalt- und Schutzeinrichtungen

### Kontakte
- [x] Schließer, allgemein
- [x] Öffner, allgemein
- [ ] Wechsler (ohne Unterbrechung)
- [x] Wechsler mit Unterbrechung
- [ ] Wechsler mit Mittelstellung
- [ ] Schließer, voreilend
- [ ] Öffner, nacheilend
- [ ] Schließer, ansprechverzögert
- [ ] Schließer, rückfallverzögert
- [ ] Öffner, ansprechverzögert
- [ ] Öffner, rückfallverzögert
- [ ] Schließer mit selbsttätigem Rückgang
- [ ] Schließer mit Rastung

### Schalter und Taster (Stromlaufplan)
- [x] Handbetätigter Schalter, allgemein
- [ ] Taster, Schließer
- [ ] Taster, Öffner
- [x] Zugschalter
- [x] Drehschalter
- [x] Kippschalter
- [x] Druckschalter
- [ ] Schlüsselschalter
- [ ] Fußschalter
- [x] Not-Aus-Taster, Öffner
- [ ] Positionsschalter (Grenztaster), Schließer
- [ ] Positionsschalter (Grenztaster), Öffner
- [x] Näherungsschalter, Schließer
- [ ] Näherungsschalter, Öffner
- [ ] Berührungsschalter
- [x] Thermische Betätigung, Schalter — *Thermische Betätigung Schalter*
- [ ] Temperaturschalter (Thermostat)
- [ ] Druckwächter
- [ ] Schwimmerschalter
- [ ] Stufenschalter, Wahlschalter
- [ ] Nockenschalter

### Schütze und Relais
- [x] Schütz, Schließer (Hauptkontakt)
- [x] Schütz, Öffner (Hauptkontakt)
- [ ] Spule, Schütz oder Relais (Antrieb, allgemein)
- [ ] Spule, anzugsverzögert (ansprechverzögert)
- [ ] Spule, abfallverzögert (rückfallverzögert)
- [ ] Spule, an- und abfallverzögert
- [ ] Spule eines Stromstoßrelais
- [ ] Spule eines Remanenzrelais
- [ ] Spule eines Wechselstromrelais
- [ ] Spule eines gepolten Relais
- [ ] Spule mit zwei Wicklungen
- [ ] Spule eines Thermorelais (Motorschutzrelais, thermischer Auslöser)
- [ ] Schütz, dreipolig (zusammenhängend)
- [ ] Hilfsschütz
- [ ] Zeitrelais
- [ ] Stromstoßschalter (Eltako)
- [ ] Halbleiterschütz (Solid-State-Relais)

### Schaltgeräte
- [x] Trennschalter, Leerschalter
- [x] Lasttrennschalter
- [x] Leistungsschalter
- [x] Erdungsschalter
- [ ] Trennschalter, dreipolig
- [ ] Lasttrennschalter, dreipolig
- [ ] Leistungsschalter, dreipolig
- [ ] Motorschutzschalter
- [ ] Sicherungslasttrennschalter

### Schutzeinrichtungen
- [ ] Sicherung, allgemein
- [ ] Sicherung mit Kennzeichnung der netzseitigen Seite
- [ ] Sicherung, dreipolig
- [ ] Sicherungstrennschalter
- [x] Leitungsschutzschalter (LS)
- [ ] Leitungsschutzschalter, dreipolig
- [x] Fehlerstromschutzschalter (FI, RCD)
- [ ] Fehlerstromschutzschalter, vierpolig
- [ ] FI/LS-Schalter (RCBO)
- [ ] Überstromauslöser
- [ ] Unterspannungsauslöser
- [ ] Überspannungsableiter
- [ ] Funkenstrecke
- [ ] Brandschutzschalter (AFDD)

---

## Teil 8: Mess-, Melde- und Signaleinrichtungen

### Messgeräte
- [ ] Messgerät, anzeigend, allgemein
- [ ] Spannungsmesser (V)
- [ ] Strommesser (A)
- [ ] Leistungsmesser (W)
- [ ] Frequenzmesser (Hz)
- [ ] Leistungsfaktormesser (cos φ)
- [ ] Ohmmeter (Ω)
- [ ] Oszilloskop
- [ ] Messgerät, schreibend
- [ ] Zähler, allgemein
- [ ] Elektrizitätszähler (Wh / kWh)
- [ ] Betriebsstundenzähler
- [ ] Impulszähler
- [ ] Thermoelement

### Melde- und Signaleinrichtungen
- [ ] Meldeleuchte, allgemein
- [ ] Meldeleuchte, blinkend
- [ ] Glimmlampe
- [ ] Lampe, allgemein (Glühlampe)
- [ ] Hupe
- [ ] Wecker, Klingel
- [ ] Summer
- [ ] Sirene
- [ ] Gong
- [ ] Lautsprecher
- [ ] Mikrofon

---

## Teil 11: Installationspläne (Gebäudeinstallation)

### Leitungen
- [ ] Leitung nach oben führend
- [ ] Leitung nach unten führend
- [ ] Leitung nach oben und unten durchführend
- [ ] Leitung auf Putz
- [ ] Leitung unter Putz
- [ ] Leitung im Putz
- [ ] Leitung im Installationskanal
- [ ] Leitung mit 2 / 3 / 5 Leitern
- [ ] Neutralleiter N
- [ ] Schutzleiter PE

### Dosen und Verteiler
- [ ] Dose, allgemein
- [ ] Abzweigdose
- [ ] Hausanschlusskasten, allgemein
- [x] Starkstrom-Hausanschlusskasten
- [ ] Verteiler, Unterverteilung
- [ ] Zählerschrank, Zählerplatz
- [ ] Zähler (kWh)

### Schalter und Taster
- [ ] Ausschalter, einpolig
- [ ] Ausschalter, zweipolig
- [ ] Ausschalter, dreipolig
- [ ] Serienschalter
- [ ] Wechselschalter
- [ ] Kreuzschalter
- [ ] Gruppenschalter
- [ ] Dimmer (Ausschalter)
- [ ] Dimmer (Wechselschalter)
- [ ] Schalter mit Kontrollleuchte
- [ ] Schalter, beleuchtet
- [ ] Zugschalter
- [ ] Zeitschalter
- [ ] Taster
- [ ] Leuchttaster
- [ ] Jalousieschalter
- [ ] Jalousietaster
- [x] Sensorschalter (Ausschalter)
- [ ] Sensortaster
- [ ] Schlüsselschalter
- [ ] Schalter, Schutzart erhöht (IP44)

### Melder und Zeitschalter
- [x] Bewegungsmelder (PIR)
- [x] Bewegungsmelder, an der Wand
- [x] Bewegungsmelder, an der Decke
- [ ] Präsenzmelder
- [ ] Dämmerungsschalter
- [ ] Zeitrelais (Treppenhausautomat)
- [ ] Stromstoßschalter
- [ ] Schaltuhr
- [x] Elektrische Uhr
- [ ] Rauchmelder
- [ ] Brandmelder, handbetätigt (Druckknopfmelder)
- [ ] Wärmemelder
- [ ] Gasmelder
- [ ] Wassermelder

### Steckdosen
- [ ] Steckdose, allgemein
- [x] Schutzkontaktsteckdose
- [ ] Zweifach-Schutzkontaktsteckdose
- [ ] Dreifach-Schutzkontaktsteckdose
- [x] Steckdose, abschaltbar
- [x] Steckdose, verriegelt
- [x] Steckdose mit Trenntrafo
- [ ] Drehstromsteckdose (CEE)
- [ ] Fernmeldesteckdose (TAE)
- [ ] Antennensteckdose
- [ ] Datensteckdose (RJ45)
- [ ] Steckdose, Schutzart erhöht (IP44)

### Leuchten
- [ ] Leuchte, allgemein
- [ ] Leuchtenauslass
- [ ] Leuchte, Wandauslass
- [ ] Leuchte mit Schalter
- [ ] Leuchte für Leuchtstofflampe
- [ ] Leuchte für 2 Leuchtstofflampen
- [ ] Leuchte für 3 Leuchtstofflampen
- [ ] Sicherheitsleuchte (Notleuchte)
- [ ] Rettungszeichenleuchte
- [x] Scheinwerfer
- [ ] Leuchte, dimmbar
- [ ] LED-Leuchte
- [ ] Leuchtenband, Lichtband

### Elektrogeräte
- [x] Elektrogerät, allgemein
- [x] Elektroherd
- [x] Backofen
- [x] Mikrowellenherd
- [ ] Kochfeld
- [ ] Dunstabzugshaube
- [x] Kühlgerät
- [ ] Gefriergerät
- [x] Geschirrspülmaschine
- [x] Waschmaschine
- [ ] Wäschetrockner
- [ ] Warmwasserbereiter (Boiler)
- [ ] Durchlauferhitzer
- [ ] Heizgerät, Elektroheizung
- [ ] Speicherheizung
- [ ] Fußbodenheizung
- [x] Ventilator
- [ ] Lüfter, Abluftventilator
- [ ] Klimagerät
- [ ] Wärmepumpe
- [ ] Ladestation (Wallbox)
- [ ] Rollladenmotor, Jalousiemotor

### Kommunikation und Signal
- [ ] Klingel
- [ ] Gong
- [ ] Türöffner
- [ ] Klingeltaster
- [ ] Türsprechstelle (Türsprechanlage)
- [ ] Haussprechstelle
- [ ] Fernsprechgerät (Telefon)
- [ ] Antenne
- [ ] Satellitenantenne
- [ ] Verstärker
- [ ] Fernsehgerät
- [ ] Rundfunkgerät

---

## Teil 12 und 13: Binäre und analoge Elemente

Only if you want logic and electronics diagrams.

- [ ] UND-Glied (&)
- [ ] ODER-Glied (≥1)
- [ ] NICHT-Glied (Inverter)
- [ ] NAND-Glied
- [ ] NOR-Glied
- [ ] XOR-Glied (Exklusiv-ODER, =1)
- [ ] Puffer (Treiber)
- [ ] Schmitt-Trigger
- [ ] RS-Flipflop
- [ ] D-Flipflop
- [ ] JK-Flipflop
- [ ] Zähler, binär
- [ ] Schieberegister
- [ ] Monoflop
- [ ] Operationsverstärker
- [ ] Komparator
- [ ] Verstärker, allgemein (Dreieck)
- [ ] Analog-Digital-Umsetzer (ADU)
- [ ] Digital-Analog-Umsetzer (DAU)
