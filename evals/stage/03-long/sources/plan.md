# Parcel Hub: the catalog gate

## Why this exists

Shop owners change their product lists many times a day: prices, stock, photos and descriptions. Each change used to go live at once, and a wrong price could reach every supplier before anyone noticed. Release 3.0 puts an automatic reviewer, called the gate, between a submitted change and the live catalog.

## How a change moves through the gate

1. The owner submits a change. Parcel Hub stores it with a number and the owner's name.
2. The gate runs three checks on it: the price is sensible, the photo files open, and the text has no banned words.
3. When every check passes, the change is published to the live catalog, and the owner sees "Live".
4. When a check fails, the change is held, and the owner sees which check failed and why.
5. A person from the support team can release a held change or send it back.

Everything above has shipped in release 3.0.

## Edge cases the team wrote down

- Two changes to the same item arrive at the same time. The later one waits until the first one is published or held, then runs against the new version.
- A check crashes. The change is held, not published. The gate runs the crashed check once more, and the owner sees "A check could not run".
- A publish stops halfway, for example when a server restarts. The gate records each step, so after the restart it finishes the publish or undoes it. A half-published change is never visible.
- A change conflicts with a newer live version. It is held, and the support person sees both versions side by side.
- A check takes longer than thirty seconds. The change is held.
- A change removes an item that has open orders. It is held for a person to decide.
- A price is below zero, or ten times the old price. It is held.
- The supplier feed is offline. The publish waits up to ten minutes, then the change is held.
- The same change is submitted twice. The second copy is ignored, and the owner sees the result of the first.
- A photo file is larger than the limit. The change is rejected before any check runs.

## What is planned

An owner will see the reason for every hold inside the app and no longer in an email. The work has not started.
