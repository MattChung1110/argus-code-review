# Privacy Notice

Argus Privacy Notice

Where data is stored
- Scan history, issues, marks, fix history, settings and incident records are stored in this computer's user folder (Windows: %LOCALAPPDATA%\CodeReviewApp; macOS: ~/Library/Application Support/CodeReviewApp; Linux: ~/.local/share/CodeReviewApp). AI keys are stored encrypted in the same folder on Windows, and in the system keyring on macOS and Linux.
  When a shared database is configured (CODEREVIEW_DB_URL), records are stored in that database.
- AI keys (one per service) are encrypted with Windows DPAPI; only the same Windows account can decrypt them.

What is sent
- Code is sent only when you choose Standard or above, or use Ask or the executive summary, and only to the AI service you chose in Settings
  (Claude sends it to Anthropic; other services such as OpenAI or Gemini send it to that service's URL).
  Recognisable keys, passwords and personal data are masked before sending; which files, how many bytes and how many items were masked are recorded in the audit log and on the Costs page.
- With "Only models on this computer", or with Ollama, LM Studio and other services on this computer, code never leaves this computer.
- Update check: at most once a day after starting, Argus reads the latest release information from GitHub (api.github.com); "Check for updates now" does the same. It sends no project content or personal data (GitHub sees this computer's IP address, as with any web page). You can turn the automatic check off in Settings → About and maintenance, and offline mode (CODEREVIEW_OFFLINE) never checks. Argus never downloads or installs anything by itself.
- Argus collects no usage statistics and has no automatic reporting. Incident records stay on this computer; to share them, you decide with "Export diagnostics".

Scanned projects
- Read only, never modified; hashes are checked before and after each scan.
- Runtime and above, the Tests page and the Feature map interface run the project's code (in a copy, in a separate process); you are asked whether you trust the project before the first time.
