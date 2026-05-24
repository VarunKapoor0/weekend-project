# Meeting Minutes — Client Kickoff
**Date:** May 17, 2026
**Attendees:** Priya Nair (Client), Marcus Hill (Client), Varun Kapoor (Engineering)
**Duration:** 45 minutes
**Location:** Zoom

---

## Context

Priya and Marcus run a small operations team at a mid-sized consultancy. They've been using a mix of Notion, Slack reminders, and Apple Notes to track team work. They want something simpler and more focused — a todo app that "looks nice" and is built around how they actually work, not how general task apps are built.

This meeting was to scope a v1 they could start using within 2-3 weeks.

---

## What they said they want

**Priya:** "Look, we don't need another full project management tool. Asana, Linear, ClickUp — they all do too much. I want something where I open it, see my list, add things, mark them done, and close the tab. That's it. But it needs to look modern. The free todo apps look like Windows 95."

**Marcus:** "I'd add: I want to group things. Right now everything just lives in one big list and I lose track. Could be tags, could be lists, could be categories — whatever you call them. The point is I want to filter and see only 'client work' or only 'admin'."

**Priya:** "Yeah, categories make sense. Three or four max though. I don't want to be managing 20 tags."

**Varun (asking):** "When you add a todo, what do you want to capture?"

**Marcus:** "Just the text and the category. Maybe a priority? Like, I have things that are 'do today' versus 'do this week.' But honestly, even that might be overkill. Keep it simple."

**Priya:** "I want priority. High, medium, low. Visual difference so high-priority stuff stands out."

**Varun:** "Persistence — where does the data live?"

**Marcus:** "I don't want to deal with logins or accounts. Just stays on my machine. If I close the browser and come back tomorrow it's still there. That's fine for v1."

**Priya:** "Agreed. We can think about sync later if we like it."

**Marcus:** "One more thing — keyboard shortcuts. I live on the keyboard. If I have to mouse around to add a todo I'll stop using it. 'N' to add, 'enter' to save, 'delete' to delete, 'space' to mark complete. That kind of thing."

**Priya:** "Yes, and dark mode. Non-negotiable."

---

## What they explicitly said they don't want

- Accounts, logins, cloud sync (for v1)
- Subtasks / nested todos
- Due dates and reminders (Priya: "If something has a due date, I put it in my calendar")
- Notifications
- Collaboration / sharing
- Recurring todos
- File attachments
- Mobile app (web works for now)
- Any AI features ("ironic given who's building it" — Marcus joking)

---

## Constraints

- Browser-based (Marcus uses a Mac, Priya uses Windows — needs to work on both)
- No installation required to use it
- Self-hostable (they want to run it locally; no SaaS)
- Budget: this is internal, they're not paying — Varun is doing it as a small build to validate the agentic pipeline approach
- Timeline: rough target of 2-3 weeks for a usable v1, but the bigger goal is to demonstrate the build approach, not hit a specific date

---

## Loose ends from the meeting

- They didn't specify what "looks modern" means exactly. Priya mentioned Linear's UI as a reference, Marcus said "anything but Windows 95"
- Unclear if categories are user-defined or come from a fixed list
- Marcus asked about exporting data — Priya said "maybe, low priority"
- No discussion of what happens if the JSON file gets corrupted

---

## Next steps (verbal commitment)

- Varun to scope and produce a backlog within the week
- Priya and Marcus to use v1 when ready and provide feedback
- Revisit in 3 weeks regardless of state
