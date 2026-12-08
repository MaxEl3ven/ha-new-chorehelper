# Changelog

## 3.1.0 – clearer setup dialog, daily reminder blueprint

- Page 1 only asks for the name and how the chore repeats ("every few weeks –
  fixed rhythm" or "some weeks after it was last completed").
- Page 2 is specific to days / weeks / months / years, asks e.g. "Interval in
  weeks" and only shows the matching fields, with explanations.
- Icons, forecast and manual updates moved to an optional "Advanced" page.
- Removed the unused "First week" field.
- Monthly: choosing both a day of the month and a weekday is now rejected
  instead of silently ignoring the day.
- New blueprint: one daily notification listing all chores that are due today
  or overdue.

## 3.0.0 – calendar removed

- The chores calendar (`calendar.chores`) has been removed. Its entity is
  deleted from the entity registry automatically on the next start.
- Removed the calendar-only options "Hide in calendar" and "Show overdue today".

## 2.2.0 – German user interface

- Setup and options dialog fully translated, including the selection lists
  (frequency, weekdays, months, "1st/2nd/last …") and explanations below the fields.
- Attribute names and the unit ("Tag"/"Tage") follow
  the Home Assistant language. Entity IDs are unchanged (`calendar.chores`).
- Services and their error messages are translated.

## 2.1.0 – maintenance release

Existing chores keep working: configuration, entity IDs, attributes, services and
the `chore_helper_loaded` event are unchanged.

### Fixed

- **"After" chores behaved like "every" chores after completing them** (#76, #39).
  `complete`, `add_date`, `remove_date` and `offset_date` now recalculate the
  schedule immediately instead of the next day.
- **Chores became overdue the day after completing them on the due day** (#33).
  Every due date on or before the last completion now counts as done.
- **Monthly and yearly chores had no due date** (#61). The UI stores numbers as
  floats (`6.0`), which broke month/year arithmetic. Numbers are now integers.
- **`ValueError: time data '' does not match format '%Y-%m-%d'`** (#63) after
  adding and removing a date. Stored date lists are now parsed defensively.
- **Changing a chore's options failed / entity "no longer provided"** (#66, #63).
  Replaced the removed `async_add_job` / `async_forward_entry_setup` APIs with
  a proper reload; the integration now supports unloading.
- **`KeyError: 'calendar'`** when removing hidden chores (#67), and the calendar
  disappearing when the chore that created it was deleted (#83). The calendar
  is now set up as a normal platform with a unique ID (still `calendar.chores`).
- "Every n weeks" lost its rhythm at the turn of the year (ISO week numbers).
- "Every n months" lost its rhythm across years when n doesn't divide 12.
- Monthly "due date offset" was ignored when the period was 1 month.
- Monthly chores with a weekday but order "None" failed to load.
- "Last week of the month" was wrong in December.
- Yearly chores on 02/29 had no due date in non-leap years.
- Custom ("Manual") chores ignored dates added with `add_date`.
- `complete` with an explicit time was interpreted as UTC, shifting late-evening
  completions to the next day.
- Diagnostics download failed for chores created in the UI.

### Changed

- No more polling every 10 seconds: chores recalculate on start, on changes and
  shortly after midnight.
- Services raise an error for unknown entities instead of silently logging.
- Service fields have date/number pickers in the UI.
- German translation.
- Requires Home Assistant 2024.6 or newer.
