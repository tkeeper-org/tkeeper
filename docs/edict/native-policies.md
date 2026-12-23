# Native transaction policies

A native intent decodes the submitted transaction, certificate, or payment mandate to obtain the inputs for policy evaluation. Its decoder determines the meaning of those fields. A client cannot supply a separate JSON description in place of the native bytes. For `ssh.certificate`, the client submits certificate fields, and Keeper encodes the signed bytes from the fields that the policy reads.

## Choose the intent and configuration

The `intent` property selects the decoder and available inputs. Configuration pins values required by that intent, such as a chain id or Stellar network passphrase:

```edict
config { chainId = 1 }
```

Use the configuration and units from the relevant guide:

| Intent | Guide | What to constrain |
| --- | --- | --- |
| `bitcoin.transaction` | [Bitcoin](../digital-assets/bitcoin.md) | Outputs, fee, selected input, and sighash |
| `evm.transaction` | [EVM](../digital-assets/evm.md) | Chain, native value, fees, and declared contract calls |
| `evm.7702` | [EVM](../digital-assets/evm.md) | Delegation chain, contract address, and account nonce |
| `evm.2612` | [EVM](../digital-assets/evm.md) | Permit domain, owner, spender, amount, nonce, and deadline |
| `evm.3009` | [EVM](../digital-assets/evm.md) | Transfer, receive, and cancellation authorizations |
| `tron.transaction` | [TRON](../digital-assets/tron.md) | Native transfers, declared contract calls, attached assets, and fees |
| `xrp.transaction` | [XRP](../digital-assets/xrp.md) | Payment type, destination, amount, and flags |
| `solana.transaction` | [Solana](../digital-assets/solana.md) | Program, instructions, account roles, and transfer amounts |
| `xlm.transaction` | [XLM and Soroban](../digital-assets/xlm.md) | Network, operations, amounts, and declared invocations |
| `x509.tbs-certificate` | [X.509](../pki/x509.md) | Certificate subject, issuer, validity, and extensions |
| `ssh.certificate` | [OpenSSH](../pki/ssh.md) | Principals, validity, forced command, source addresses, and extensions |
| `ap2.mandate` | [AP2](../ai/agentic-payments/ap2.md) | Mandate chain, merchant, currency, and purchase amounts |
| `mcintent.mandate` | [Mastercard VI](../ai/agentic-payments/mcintent.md) | Credential context and requested payment actions |

Each guide contains a complete authority and the API artifact it accepts. Build Keeper with the required feature and platform before loading it.

## Pass transaction data to functions

Every blockchain transaction intent provides `transaction` with the intent's `Transaction` type. Pass it to a function to inspect decoded amounts, fees, and other transaction fields. Bitcoin includes inputs, outputs, resolved previous outputs, totals, and signing details. XRP includes payment fields and batch payments. TRON, Solana and XLM expose contracts, instructions, and operations respectively. Existing root inputs and effects remain available.

Contract and program declarations expose decoded methods in their own namespaces. In these authorities, `Transaction` contains the transaction metadata for that binding. Pass a method value or its call list separately when a function also needs decoded arguments. See [Types and input schemas](types-and-inputs.md#types-provided-by-native-intents) for parameter types.

## Declare an EVM call

```edict
authority "token-transfer" {
    intent = "evm.transaction"
    version = "1"
    config { chainId = 1 }

    contract token: evm {
        address = "0x1111111111111111111111111111111111111111"
        fn transfer(to: address, amount: uint256)
    }

    policy "token-transfer" {
        allow when {
            transaction.chainId == 1
            transaction.value == 0
            token.transfer.to == "0x2222222222222222222222222222222222222222"
            token.transfer.amount > 0
            token.transfer.amount <= 100000000
        }
    }
}
```

These are placeholder addresses. Replace them with the intended deployed contract and recipient. The contract declaration provides the policy namespace automatically: `token.transfer.to` and `token.transfer.amount` are decoded parameters. No additional `input` declaration is needed. `transaction` exposes native transaction facts and has the intent's `Transaction` type.

The decoder checks the declared destination, selector and argument layout before the rules run. Native integer arguments and integral transaction facts have Edict type `Integer`. Amounts remain in raw token units. An EVM `uint256` also defines native encoding and range checks that an ordinary JSON `Integer` declaration does not provide.

EVM `bytes` and `bytesN` arguments use `Bytes`. Solana and Soroban `bytes` arguments use the same type. Use methods such as `call.payload.slice(0, 4)` to inspect their contents. Fixed EVM byte arguments retain their declared byte length.

TRON uses `contract token: tron` with the same ABI wire types, tuples, structs, and arrays. Contract addresses accept Base58Check or 21-byte hex with prefix `41`. Decoded addresses use Base58Check. Use `tron.addressEquals` to compare either representation. The [TRON guide](../digital-assets/tron.md) includes a complete authority.

## Wire structs and ordinary structs

A `struct` inside a contract or program describes a native argument layout using that protocol's wire types. A document-level struct describes ordinary Edict data using `Text`, `Integer`, `Number`, `Boolean`, lists, maps, and optional values.

EVM declarations use the actual ABI signature and tuple layouts. A Soroban declaration specifies the contract address and method with its XDR value types. In Solana, declare the program and instruction discriminator along with the argument layout and required account roles. These declarations do not fetch an ABI, spec, or IDL from the network.

A declaration only works when Keeper has installed the corresponding module. It cannot load an extension from a file or URL. An unknown module or incompatible layout is rejected.

Several contracts or programs may be declared in one authority. Several declarations may also share an address. Each declaration has a separate namespace. Conflicting descriptions of one selector or method, and overlapping Solana instruction discriminators, are rejected when Keeper loads the authority. Every submitted native call must match a declared method.

For EVM and TRON, exactly one declared method must match the call. When the authority declares several methods, each matching member contains the decoded parameters and methods that do not match the call are `null`. Guard an optional method before reading its parameters:

```edict
allow "transfer" when {
    usdc.transfer != null
    usdc.transfer.to == treasury
    usdc.transfer.amount > 0
    usdc.transfer.amount <= 1000
    transaction.value == 0
}
```

Here `usdc` is a declared contract and `treasury` is an authority constant. Adding another method makes previously required method inputs optional, so unguarded access fails compilation. Declaring a method permits decoding it. The policy must authorize the call through `allow`, `require`, or its fallback.

Solana and Soroban may contain several instructions or operations. Their method members are lists of decoded calls, including an empty list when that method is absent. `system.transfer.all(transfer -> transfer.lamports <= 1000)` checks each matching instruction. Parameters are direct fields on each element. Counts and sums remain available for whole-transaction constraints.

## Cover the whole action

A permitted call name alone is insufficient. Constrain the recipient or spender and the amount. Check account roles and any grant of authority too. Also constrain transaction-level fields that matter, such as native value, fee, chain, or network.

Check counts and allowed operation types when extra actions must be rejected. A transaction containing one permitted transfer and another operation needs an explicit whole-transaction policy. `all` on an empty list is true, so combine it with a count when at least one call is required.

Decoding establishes what the submitted bytes contain. It does not simulate contract execution, prove a token's price or fetch current chain state. The app constructs transactions and supplies any required trusted context. After approval, it broadcasts the bytes and checks settlement.

Continue with [Errors and execution limits](errors-and-limits.md).
