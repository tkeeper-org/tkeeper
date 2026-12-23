# Policies for agent actions

Use a [JWT authority](../signing-and-authorities/jwt.md) to give an agent short-lived access to a service that verifies tokens. Use an [OpenSSH user certificate](../pki/ssh.md) for one command on a host. Use a typed JSON authority for a service action, or AP2/Mastercard VI for a payment credential.

See the [policy guide](../signing-and-authorities/arbitrary-and-typed.md) for the complete document and command format. [Edict](../signing-and-authorities/edict.md) describes rules and conditional approval requirements.
