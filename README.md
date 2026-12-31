# heliopause-signing

Builds, tests and signs the Windows launcher of [Heliopause](https://github.com/madebywelch/heliopause). The launcher's source lives there, in `Tools/Updater`. Nothing is built from here except what that public source says.

- Nobody hands in a finished file. Every launcher is built from one public commit.
- Two hours pass between a tested launcher and its signature. In that time it can be stopped.
- No signing key and no password for the signing service is stored here. The service only answers the job `signing` on the branch `main` of this repository.

Pull requests are not used. Please report problems in the game's repository.
