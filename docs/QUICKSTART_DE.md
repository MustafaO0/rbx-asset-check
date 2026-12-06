# RbxAssetCheck – schnell starten

Das Tool durchsucht eine gespeicherte Roblox-Datei nach Asset-Verweisen. Du siehst beispielsweise, welche Animation, welcher Sound oder welche Textur eine auffällige ID verwendet.

Voraussetzung: **Python 3.10 oder neuer**. Zusätzliche Python-Pakete brauchst du zum Starten aus dem Projektordner nicht.

## 1. Projektordner öffnen

Entpacke die ZIP-Datei und öffne den Ordner `rbx-asset-check`. Darin liegen die `README.md` und der Unterordner `rbx_asset_check`.

Unter Windows kannst du im Explorer oben in die Adressleiste klicken, `powershell` eingeben und Enter drücken. Das öffnet PowerShell direkt in diesem Ordner.

Prüfe Python:

```powershell
python --version
```

Falls dein Python über den Windows-Launcher läuft, verwende `py` statt `python` in den folgenden Befehlen.

## 2. Erst die Demo ausprobieren

```powershell
python -m rbx_asset_check examples/demo.rbxlx --format html --output demo-report.html
```

Öffne danach `demo-report.html` per Doppelklick. Die Beispieldatei enthält absichtlich auffällige und fehlerhafte Verweise. Die IDs sind Testdaten und wurden nicht auf Verfügbarkeit bei Roblox geprüft.

## 3. Dein Roblox-Projekt als XML speichern

**Ganzes Spiel beziehungsweise Place:**

1. Öffne dein Projekt in Roblox Studio.
2. Wähle im Menü **File** die Option **Save to File** oder **Download a Copy**.
3. Wähle als Dateityp **Roblox XML Place Files (`.rbxlx`)**.
4. Speichere die Datei zum Beispiel als `MeinSpiel.rbxlx`.

**Einzelnes Modell:** Rechtsklick auf das Modell im Explorer → **Save to File** → XML-Modellformat **`.rbxmx`** auswählen.

Roblox erklärt diese Formate in der [Datei-Dokumentation](https://create.roblox.com/docs/projects/place-files) und den Modellexport im [Rojo-Leitfaden](https://create.roblox.com/docs/projects/rojo/partially-managed). Die binären Formate `.rbxl` und `.rbxm` werden von diesem Tool nicht gelesen.

## 4. Bericht für dein Spiel erstellen

Liegt `MeinSpiel.rbxlx` im Projektordner, nutze:

```powershell
python -m rbx_asset_check MeinSpiel.rbxlx --format html --output mein-bericht.html
```

Liegt die Datei woanders, gib den ganzen Pfad an. Pfade mit Leerzeichen gehören in Anführungszeichen:

```powershell
python -m rbx_asset_check "C:\Users\DeinName\Downloads\Mein Spiel.rbxlx" --format html --output mein-bericht.html
```

Ersetze den Beispielpfad durch den tatsächlichen Pfad deiner Datei. Öffne anschließend `mein-bericht.html` im Browser.

Der Bericht zeigt die betroffene Datei, den Objektpfad, die Eigenschaft und den ursprünglichen Wert. So findest du die Stelle in Studio wieder.

Im Objektpfad trennt `/` die Namen. Enthält ein Objektname selbst einen Schrägstrich, wird dieser als `~1` angezeigt; eine Tilde `~` wird zu `~0`.

## Was bedeuten die Meldungen?

| Anzeige | Bedeutung |
| --- | --- |
| **Error** | Ein erkanntes ID-Format ist falsch aufgebaut, beispielsweise `rbxassetid://abc`. |
| **Warning** | Schau dir den Wert an, beispielsweise eine Null-ID, einen temporären Verweis oder Leerzeichen. |
| **Info** | Der Wert braucht Kontext. Ein leeres Feld kann etwa absichtlich erst beim Spielen gesetzt werden. |

Mehrfach verwendete IDs werden als gemeinsame Nutzung gesammelt. Das ist normalerweise kein Fehler.

**Der Bericht prüft die gespeicherten Verweise offline.** Ob ein Asset freigegeben ist, dir gehört, moderiert wurde oder im Spiel geladen werden darf, musst du weiterhin über Roblox prüfen. Auch Werte, die dein Code erst während des Spielens erzeugt, sind hier nicht vollständig sichtbar.

Das Tool verändert deine Exportdatei nicht und greift nicht auf deine laufende Studio-Sitzung zu. Die fertigen Berichte können Dateipfade, Objektnamen und Asset-IDs enthalten; beachte das, wenn du sie weitergibst.

## Weitere Befehle

Bericht direkt in PowerShell anzeigen:

```powershell
python -m rbx_asset_check MeinSpiel.rbxlx
```

Alle XML-Exporte in einem Ordner samt Unterordnern prüfen:

```powershell
python -m rbx_asset_check ./exports --format html --output alle-assets.html
```

JSON für andere Programme speichern:

```powershell
python -m rbx_asset_check MeinSpiel.rbxlx --format json --output bericht.json
```

Hilfe anzeigen:

```powershell
python -m rbx_asset_check --help
```

## Wenn etwas nicht klappt

| Meldung oder Problem | Nächster Schritt |
| --- | --- |
| `No module named rbx_asset_check` | Öffne PowerShell im entpackten Projektordner, in dem der Unterordner `rbx_asset_check` liegt. |
| Datei nicht gefunden | Prüfe den Dateinamen und Pfad. Setze einen Pfad mit Leerzeichen in Anführungszeichen. |
| Binäre Datei wird abgelehnt | Speichere in Studio eine XML-Kopie als `.rbxlx` oder `.rbxmx`. Bloßes Umbenennen wandelt das Format nicht um. |
| XML kann nicht gelesen werden | Exportiere die Datei erneut aus Studio und prüfe, ob sie vollständig gespeichert wurde. |
| Bericht zeigt keine Fehler, Asset lädt trotzdem nicht | Prüfe in Roblox die Asset-Berechtigungen, Verfügbarkeit und den Code, der das Asset lädt. |

Die Demo ist ein schneller Test für die Installation. Eigene Exportdateien musst du für diesen Test nicht verändern.
