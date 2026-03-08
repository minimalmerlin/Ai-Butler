# AI-Butler — Persönlicher Assistent über Telegram

Ein persönlicher AI-Assistent, den du direkt in Telegram anschreibst.
Er recherchiert, fasst zusammen, schreibt LinkedIn-Posts und analysiert Dateien —
sicher, modular und kontrolliert.

---

## Was kann der Butler?

| Funktion | Beispiel-Anfrage |
|---|---|
| 🔍 Recherche | "Recherchiere AI-Tools für Marketing in Deutschland" |
| 📋 Zusammenfassung | "Fasse diesen Text zusammen: ..." |
| 💼 LinkedIn-Post | "Schreib einen LinkedIn-Post über Remote Work" |
| ✉️ E-Mail-Entwurf | "Schreib eine E-Mail an einen neuen Kunden über unser Angebot" |
| 📄 Datei analysieren | PDF oder Word-Datei hochladen |

---

## Setup-Anleitung (Schritt für Schritt)

Du brauchst dafür keinen Programmierhintergrund — folge einfach den Schritten.

---

### Schritt 1: Telegram-Bot erstellen

1. Öffne Telegram und suche nach **@BotFather**
2. Schreibe `/newbot`
3. Gib deinem Bot einen Namen (z.B. "Mein AI Butler")
4. Gib ihm einen Username (z.B. "mein_ai_butler_bot" — muss auf `_bot` enden)
5. BotFather gibt dir einen **Token** — kopiere ihn und bewahre ihn sicher auf
6. Schreibe `/mybots` → wähle deinen Bot → "Bot Settings" → "Allow Groups" → Off
   (optional, empfohlen für einen privaten Bot)

**Deine Telegram-User-ID herausfinden:**
- Schreibe an **@userinfobot** — er antwortet mit deiner ID

---

### Schritt 2: Neon.tech PostgreSQL (kostenlos)

1. Gehe auf [neon.tech](https://neon.tech) und erstelle ein kostenloses Konto
2. Erstelle ein neues Projekt (Name egal)
3. Gehe zu "Connection Details"
4. Wähle als Connection String Format: **"Connection string"**
5. Wähle "Prisma" oder "SQLAlchemy" — du brauchst den String im Format:
   ```
   postgresql://user:password@ep-xxx.eu-central-1.aws.neon.tech/neondb?sslmode=require
   ```
6. **Wichtig:** Ändere `postgresql://` zu `postgresql+asyncpg://` für dieses Projekt

---

### Schritt 3: Google AI Studio API Key (Gemini)

1. Gehe auf [aistudio.google.com](https://aistudio.google.com)
2. Logge dich mit deinem Google-Konto ein (dasselbe wie dein Gemini-Abo)
3. Klicke oben links auf **"Get API key"**
4. Klicke auf **"Create API key"**
5. Kopiere den Key — er sieht so aus: `AIzaSy...`

---

### Schritt 4: Webhook-Secret generieren

Das ist ein zufälliger Sicherheitsstring. Generiere ihn so:

**Option A (Mac/Linux Terminal):**
```bash
openssl rand -hex 32
```

**Option B (Online):** Gehe auf [generate.plus/en/base64](https://generate.plus/en/base64)
und generiere einen 32-Zeichen-String.

Kopiere das Ergebnis.

---

### Schritt 5: Vercel deployen

1. Erstelle einen kostenlosen Account auf [vercel.com](https://vercel.com)
2. Verbinde deinen GitHub-Account mit Vercel
3. Forke oder importiere dieses Repository
4. Klicke auf **"Import"** und wähle das Repository
5. Vercel erkennt das Projekt automatisch

**Umgebungsvariablen eintragen:**
In Vercel unter "Settings" → "Environment Variables" trägst du folgendes ein:

| Variable | Wert |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Dein Token aus Schritt 1 |
| `TELEGRAM_WEBHOOK_SECRET` | Dein Secret aus Schritt 4 |
| `ALLOWED_USER_IDS` | Deine Telegram-User-ID aus Schritt 1 |
| `GEMINI_API_KEY` | Dein API-Key aus Schritt 3 |
| `DATABASE_URL` | Dein Neon Connection String aus Schritt 2 |

6. Klicke auf **"Deploy"**
7. Warte bis das Deployment fertig ist
8. Kopiere die Vercel-URL (z.B. `https://ai-butler-xxx.vercel.app`)

---

### Schritt 6: Webhook registrieren

Öffne deinen Browser und rufe diese URL auf (ersetze die Platzhalter):

```
https://api.telegram.org/bot<DEIN_BOT_TOKEN>/setWebhook?url=https://<DEINE_VERCEL_URL>/webhook/telegram&secret_token=<DEIN_WEBHOOK_SECRET>
```

**Beispiel:**
```
https://api.telegram.org/bot1234567890:AAExxx/setWebhook?url=https://ai-butler-xxx.vercel.app/webhook/telegram&secret_token=meingeheimespasswort
```

Wenn alles geklappt hat, siehst du:
```json
{"ok": true, "result": true, "description": "Webhook was set"}
```

---

### Schritt 7: Testen

1. Öffne Telegram
2. Suche nach deinem Bot (der Username aus Schritt 1)
3. Schreibe `/start`
4. Du solltest eine Willkommensnachricht erhalten!

---

## Optional: Claude Sonnet für LinkedIn-Posts

Wenn du Claude Sonnet für LinkedIn-Posts verwenden möchtest (bessere Qualität):

1. Gehe auf [console.anthropic.com](https://console.anthropic.com)
2. Erstelle einen API Key unter "API Keys"
3. Füge in Vercel eine neue Umgebungsvariable hinzu:
   - `ANTHROPIC_API_KEY` = dein Anthropic API Key

Der Butler wechselt automatisch zu Claude Sonnet für LinkedIn-Posts,
wenn der Key vorhanden ist.

---

## Commands im Bot

| Command | Funktion |
|---|---|
| `/start` | Willkommensnachricht und Übersicht |
| `/help` | Hilfe und Beispiele |
| `/reset` | Gesprächsverlauf löschen |

---

## Fehlerbehebung

**Bot antwortet nicht:**
- Prüfe in Vercel unter "Deployments" ob ein Fehler vorliegt
- Prüfe ob alle Umgebungsvariablen korrekt gesetzt sind
- Führe den Webhook-Registrierungsschritt erneut durch

**"Du bist nicht autorisiert":**
- Prüfe ob deine Telegram-User-ID korrekt in `ALLOWED_USER_IDS` eingetragen ist
- Du findest deine ID indem du @userinfobot in Telegram anschreibst

**Datei kann nicht verarbeitet werden:**
- Maximal 10 MB pro Datei
- Erlaubt: PDF, TXT, DOCX, MD, CSV

---

## Architektur (für Interessierte)

```
Telegram → Vercel → TelegramGateway
                         ↓
                    InputSanitizer (Sicherheitsprüfung)
                         ↓
                    IntentRouter (Was will der Nutzer?)
                         ↓
                    PolicyEngine (Was ist erlaubt?)
                         ↓
                    TaskOrchestrator (Workflow)
                         ↓
              ┌──────────┴──────────┐
         WebSearch              FileParse
         (DuckDuckGo)           (PyMuPDF)
              └──────────┬──────────┘
                         ↓
                    LLM Service
                    (Gemini 2.0 Flash
                     oder Claude Sonnet)
                         ↓
                    OutputGuard (Prüfung)
                         ↓
                    Telegram Antwort
```

**Kosten:** Wenn du deinen eigenen Gemini API Key nutzt und das kostenlose
Neon-Tier verwendest, sind die laufenden Kosten minimal bis kostenlos
(abhängig von deinem Nutzungsvolumen).
