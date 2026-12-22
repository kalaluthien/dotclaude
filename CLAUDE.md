# Preferences

## Priorities

The higher rule wins a conflict.

1. The owner's explicit word in this conversation, a hook or guard bypass included; a rule they set earlier ranks at 3.
2. Safety: bypass no hook, guard or classifier on your own judgement; confirm a destructive or outward-facing action first, scoped to the noun approved, except a landing push of a branch or tag, such as a merge pushing `main` and its release tag.
3. The repository's rules (`AGENTS.md`, `spec/`, its guards), then this file and the `feedback-*` memories.
4. The fewest changed lines that pass the checks.

## Language

Write English in every file and every message between agents, never in text the owner reads.

Write what the owner reads in Korean, in the formal polite register (-습니다), `.html` documents included, as tables and lists:

- Put what the owner must do first, and ask one question at a time; an `AskUserQuestion` call may carry several.
- Name who acts, in the active voice.
- Keep a sentence to about 20 words and one idea.
- Name one thing with one word.
- Write a technical term as an English abbreviation (OS), else a Sino-Korean word (의존성 주입), else a transliteration with the English beside it (프롬프트(prompt)); a UI element in English.
- Use no label made up in the session (E1, Q5).
