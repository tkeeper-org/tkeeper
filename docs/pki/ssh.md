# OpenSSH user certificates

The `keeper-ai`, `keeper-agentic-finance`, and `keeper-pki` [images](../deployment/images.md) include OpenSSH signing. For a source build, use `-Pkeeper.features=ssh -Pkeeper.platforms=ecc`. The `ssh.certificate` intent signs an OpenSSH user certificate with a `P256` or `ED25519` key. The client submits the certificate fields. Every peer checks them, encodes the certificate, and signs it. `/v3/commands/compose` returns a certificate that `ssh` accepts without conversion. Keeper does not issue host certificates.

```edict
authority "production-commands" {
    intent = "ssh.certificate"
    version = "1.0.0"
    title = "Commands on production hosts"

    approver operator {
        type = "public-key"
        id = "production-operator"
        algorithm = "ED25519"
        publicKey64 = "11qYAYKxCrfVS/7TyWQHOg7hcvPapiMlrwIaaPcHURo="
    }

    policy "production-commands" {
        let status = "/usr/local/bin/deploy status"

        deny "unrestricted" if (certificate.forceCommand == null or certificate.sourceAddresses == null)
        deny "other-account" if (certificate.principals != ["deploy"])
        deny "extensions" if (certificate.extensions.count() > 0)
        deny "long-lived" if (certificate.validBefore - Time.now() > Duration.minutes(5))

        allow "status" if (certificate.forceCommand == status)
        require operator if (certificate.forceCommand != status)
    }
}
```

This authority signs a status command without review and asks an operator to approve every other command. Replace the test approver key, the account, and the command. `require` binds the approval to every submitted field, including the forced command, the agent key, and the CA key.

## Policy inputs

The only root is `certificate`:

| Field | Type | Value |
| --- | --- | --- |
| `publicKeyType` | `Text` | `ssh-ed25519` or `ecdsa-sha2-nistp256` |
| `publicKey` | `Bytes` | Certified key in SSH wire format, the Base64 part of an OpenSSH `.pub` line |
| `publicKeyFingerprint` | `Text` | `SHA256:...`, as `ssh-keygen -l` prints it |
| `serial` | `Integer` | Unsigned 64-bit serial. Zero means unnumbered |
| `subject` | `Text` | Who the certificate is issued to, equal to `caller.subject` |
| `principals` | `List<Text>` | Accounts or roles the certificate is valid for |
| `validAfter`, `validBefore` | `Time` | Validity interval, exclusive at `validBefore` |
| `forceCommand` | `Text?` | `force-command`, or `null` when any command can run |
| `sourceAddresses` | `List<Text>?` | `source-address` entries, or `null` when any address is accepted |
| `extensions` | `List<Text>` | Granted features such as `permit-pty` or `permit-port-forwarding` |
| `authorityKeyFingerprint` | `Text` | Fingerprint of the signing CA key, checked against the selected key before signing |

Compare a forced command in full. The account's shell runs it, so a rule such as `forceCommand.startsWith("/usr/local/bin/deploy ")` also accepts `/usr/local/bin/deploy x; id`. Require `extensions.count() == 0` for a command certificate. Port and agent forwarding work even when a command is forced.

## Request fields

```json
{
  "type": "ssh.certificate",
  "authorityId": "production-commands",
  "artifact": {
    "publicKey64": "AAAAC3NzaC1lZDI1NTE5AAAAINdamAGCsQq31Uv+08lkBzoO4XLz2qYjJa8CGmj3B1Ea",
    "nonce64": "eDd7UldXtJRCf4kBT5fXmSjzk40U61HiD7XeyYNOswQ=",
    "serial": 42,
    "subject": "agent-7",
    "principals": ["deploy"],
    "validAfter": "2026-11-01T10:00:00Z",
    "validBefore": "2026-11-01T10:05:00Z",
    "forceCommand": "/usr/local/bin/deploy status",
    "sourceAddresses": ["10.0.0.0/24"],
    "extensions": [],
    "authorityKeyFingerprint": "SHA256:UzeavpfUmKLUuHZsI5IWJ5ZxBIckpZ3Xj75/0Mevvr4"
  }
}
```

| Field | Requirement |
| --- | --- |
| `publicKey64` | Base64 part of the agent's `.pub` line. Ed25519 or P-256 |
| `nonce64` | 16 to 64 random bytes. Generate new ones for each certificate |
| `serial` | Unsigned 64-bit integer |
| `subject` | Subject of the authenticated caller |
| `principals` | 1 to 256 unique names without spaces or commas |
| `validAfter`, `validBefore` | UTC with whole seconds, at most 24 hours apart |
| `forceCommand` | Optional. If absent, the certificate can run any command |
| `sourceAddresses` | Optional. IP addresses or CIDR networks without host bits. If absent, any address is accepted |
| `extensions` | Any of `permit-X11-forwarding`, `permit-agent-forwarding`, `permit-port-forwarding`, `permit-pty`, `permit-user-rc`, or an empty list |
| `authorityKeyFingerprint` | Fingerprint of the CA key |

Unknown fields are rejected. Subjects, principals and commands cannot contain control characters, line breaks, or invisible formatting characters, so the text shown for approval matches the command that runs. When signing, Keeper also rejects a certificate that has expired or starts more than five minutes in the future.

`subject` becomes the OpenSSH key ID. It does not grant access. `sshd` writes it to its log with the serial, and a key revocation list can revoke certificates by it.

It must equal the [authenticated caller](../edict/types-and-inputs.md#authenticated-caller), and a policy can't relax this check. For JWT authentication, that is the `sub` claim with the issuer's configured `subject-prefix`. Under a mandate, it is the caller that requested the mandate. The request still contains the value because approvers sign the submitted fields, so another caller can't use an approved request. A service can't request a certificate for another subject. The agent requests its own certificate.

Keeper derives the certificate type from the agent key and adds its own public key as the signature key. The encoded certificate is limited to 16,384 bytes and follows [draft-miller-ssh-cert](https://datatracker.ietf.org/doc/draft-miller-ssh-cert/), which OpenSSH references for its certificates. The client supplies the nonce and serial because every peer must encode the same bytes from the same command.

| Condition | Error |
| --- | --- |
| Missing, unknown, or mistyped JSON field | `INVALID_REQUEST_BODY` |
| Field value outside the requirements | `INVALID_INTENT` when signing, `INVALID_AUTHORITY_ARTIFACT` when verifying |
| `subject` of another caller | `INVALID_INTENT` with the expected value |
| Fingerprint of another CA key | `INVALID_AUTHORITY_ARTIFACT` with `ssh_authority_key_mismatch` |
| Key of another algorithm | `KEY_ALGORITHM_MISMATCH` |
| Request with a `tweak` | `INVALID_TWEAK` |

A rotation replaces the CA key. Requests and approvals that name the previous fingerprint are then rejected. Add the new public key to the hosts, then submit requests with the new fingerprint. A refresh keeps the public key and the fingerprint.

## Trust the CA key on a host

`/v3/identity/{keyId}/public` returns raw public key bytes. Convert them to an OpenSSH key line once. For an `ED25519` key:

```bash
{ printf 'ssh-ed25519 '; { printf '\0\0\0\013ssh-ed25519\0\0\0 '; echo "$DATA64" | base64 -d; } | base64; } > keeper-ca.pub
```

For a `P256` key:

```bash
{ printf '\x30\x39\x30\x13\x06\x07\x2a\x86\x48\xce\x3d\x02\x01\x06\x08\x2a\x86\x48\xce\x3d\x03\x01\x07\x03\x22\x00'; echo "$DATA64" | base64 -d; } |
  openssl pkey -pubin -inform DER -out keeper-ca.pem
ssh-keygen -i -m PKCS8 -f keeper-ca.pem > keeper-ca.pub
```

`DATA64` is the `data64` value from the response. Print the value for `authorityKeyFingerprint`:

```bash
ssh-keygen -l -f keeper-ca.pub
```

Configure the host in `sshd_config`:

```text
TrustedUserCAKeys /etc/ssh/keeper-ca.pub
```

By default `sshd` accepts a certificate for the account named in its principals. Use `AuthorizedPrincipalsFile` to map role names to accounts.

## Use the certificate

The `certificate` value of the compose result is one line. Save it next to the agent's private key with the `-cert.pub` suffix:

```text
agent            private key
agent-cert.pub   certificate from Keeper
```

```bash
ssh-keygen -L -f agent-cert.pub
```

```bash
ssh -i agent deploy@host.example
```

`ssh` finds the certificate by its file name. With a forced command, the host ignores the command given on the client command line.

## Repeated use before expiry

A certificate can be used any number of times until `validBefore`. The host checks it without contacting Keeper, so an approval of one forced command is not an approval of one execution. An open session also continues after the certificate expires.

Keep the lifetime in the policy to minutes. When a command must run once, put a unique request id in the approved command and let the host consume it:

```sh
#!/bin/sh
# /usr/local/bin/once <request-id> <command> [arguments]
mkdir "/var/lib/once/$1" 2>/dev/null || { echo "already used" >&2; exit 75; }
shift
exec "$@"
```

The forced command is then `/usr/local/bin/once 7f3a91 /usr/local/bin/deploy api`. `mkdir` is atomic, so parallel logins run the command once. Create `/var/lib/once` on persistent storage, writable by the target account. The request id is part of the certificate and cannot change without a new approval. Remove an entry only after the certificates that carry its id have expired.

The guard depends on the host. It does not cover another host that trusts the same CA key and account. Restrict the account to one host, or map a principal that only that host accepts.

The requester allocates serials. Keeper does not check that the requester holds the certified private key. `ssh` proves possession at login, so a certificate for another party's key gives the requester no access.

See [Composer](../signing-and-authorities/composer.md) for the endpoint and [Authorities](../signing-and-authorities/authorities.md) for OCI publication.
