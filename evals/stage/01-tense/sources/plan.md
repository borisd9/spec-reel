# Parcel Hub: upload retry

## Why this exists

Parcel Hub lets small shops send product photos and price lists to their suppliers. Until now, when a connection dropped during an upload, the shop owner saw an error and had to start the whole upload again by hand. On a slow connection many owners gave up halfway, and suppliers received catalogs with missing photos. Support handled about forty "my upload disappeared" requests every week.

## What has shipped

Automatic retry shipped in release 2.4. When the connection drops during an upload, Parcel Hub now waits two seconds and sends the file again without asking the owner. The owner sees a small "Retrying" label next to the file while this happens. The retry keeps the part of the file that already arrived, so only the missing part is sent again. In the first month after release, support requests about lost uploads fell from about forty to about twelve a week.

## What is planned

Two follow-up changes are planned for the next quarter. Neither one has been started.

- A retry limit of three attempts. Today Parcel Hub retries without end, so a file that can never upload, for example a file the supplier blocks, keeps the connection busy and the owner waiting. After three failed attempts, the upload will stop and show the owner a clear message with a "Try again" button.
- A status page. Owners will be able to open one page that lists every upload of the day with its state: waiting, sending, retrying, done or failed. The page will replace the small "Retrying" label.

## How the retry works today

1. The owner picks files and Parcel Hub starts sending them one at a time.
2. If the connection drops, the app marks the file as retrying and waits two seconds.
3. The app asks the server how many bytes of the file it already has.
4. The app sends the rest of the file from that point.
5. When the server has every byte, the file is marked done and the next file starts.

## Order of work

The team agreed to build the retry limit first and the status page second, because the limit removes the worst waiting cases and the page needs the limit's failed state to show anything useful. Support will keep counting "my upload disappeared" requests every week, so the team can compare the numbers after each change.
