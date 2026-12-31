# heliopause-signing

Builds, tests and signs the Windows launcher of [Heliopause](https://github.com/madebywelch/heliopause). The launcher's source lives there, in `Tools/Updater`. Nothing is built from here except what that public source says.

- Nobody hands in a finished file. Every launcher is built from one public commit.
- Two hours pass between a tested launcher and its signature. In that time it can be stopped.
- No signing key and no password for the signing service is stored here. The service only answers the job `signing` on the branch `main` of this repository.

Pull requests are not used. Please report problems in the game's repository.

## How it runs

`windows.yml` looks once an hour whether the game's source names a new launcher number. It then builds the last and the new launcher from source, lets the last one update to the new one on Windows, crashes the new one and checks that the last one comes back. A message goes out, two hours pass, and only then the file is signed and published here as `windows-N` with its SHA-256 and an attestation. At most one a day.

A run by hand is dry unless it is said otherwise: it does everything but sign and publish. The repository variable `SIGN_WINDOWS` switches the hourly run on.

A cancelled launcher stays blocked by its `review-N-RUN` tag. To try the same number again, look into the reason, remove that tag and start a new run. `attempt-TIME` tags stay.
