# Types and input schemas

The schema defines which values a policy can read. Keeper validates a custom request against that schema before evaluating any rule. A field that happens to appear in JSON is not available to a policy unless the document declares it.

## Value types

| Type | Accepted value |
| --- | --- |
| `Text` | String, including an empty string |
| `Bytes` | Immutable byte sequence; Base64 string at a custom JSON boundary |
| `Time` | UTC timeline value; ISO timestamp at a custom JSON boundary |
| `Duration` | Elapsed time; ISO duration at a custom JSON boundary |
| `Integer` | Exact signed integer within the numeric limits |
| `Number` | Exact decimal number. Accepts `Integer` values through exact widening |
| `Boolean` | `true` or `false` |
| `List<T>` | Ordered list whose elements all match `T` |
| `Map<Text, T>` | Object whose arbitrary text keys all have values matching `T` |
| `T?` | A value matching `T`, or `null` |
| A declared struct | Object with the declared fields and no additional fields |

`100` has type `Integer`. `100.0` has type `Number`. An `Integer` widens to `Number` when required by an annotation, parameter or mixed expression, including inside lists, maps, and records. Converting a `Number` expression to `Integer` requires `integer(value)`, which rejects a fractional value. `"100"` remains text and `true` remains a Boolean.

At an input boundary, an `Integer` field accepts numeric values that are exactly integral, including JSON `100.0`. Fractions and text are rejected before any policy rule runs. The type itself permits negative values. Declare a protocol range or add a policy condition when the value must be nonnegative. Native integer widths such as `uint256` and `u64` retain their protocol ranges.

A list needs one compatible element type. Mixing `Integer` and `Number` produces `List<Number>`. A record may contain fields of different types.

See [Bytes, time, and module functions](bytes-time-and-functions.md) for literals, conversions, methods, and time arithmetic.

## Define reusable records with `struct`

```edict
struct Address {
    country: Text
    postalCode: Text?
}

struct Recipient {
    address: Address
    active: Boolean = true
    tags: List<Text> = []
}
```

`Recipient` reuses `Address` rather than repeating its fields. Nested structs, lists and maps are checked recursively. A struct may refer to another struct declared later in the document, but a cycle such as `Node` containing `List<Node>` is rejected.

These are closed records. An undeclared `region` field in an `Address` is invalid, even when no rule reads it. Use a map when the field names are supplied at runtime.

## Bind a type to an input root

For a custom Keeper authority, declare one root named `request`. Its type must be a record or a map. With a reusable root type:

```edict
struct PaymentRequest {
    amount: Number
    recipient: Recipient
}

input request: PaymentRequest
```

The inline form is convenient when the root type is used only once:

```edict
input request {
    amount: Number
    recipient: Recipient
}
```

Both forms expose `request.amount` and `request.recipient` to the rules. The submitted `artifact.typed` is the root object itself:

```json
{"amount":250,"recipient":{"address":{"country":"AE"}}}
```

Keeper derives the command schema from the authority document. Declare one object input named `request` for a custom signing authority, or `claims` for a [JWT authority](../signing-and-authorities/jwt.md).

## Required, optional, and defaulted fields

```edict
input request {
    amount: Number
    note: Text?
    active: Boolean = true
    tags: List<Text> = []
}
```

| Field | If absent | If explicitly `null` |
| --- | --- | --- |
| `amount` | Invalid input | Invalid input |
| `note` | Becomes `null` | Accepted |
| `active` | Uses `true` | Invalid input |
| `tags` | Uses `[]` | Invalid input |

A default applies only when a field is absent. To accept explicit null, declare an optional type. Defaults must be known at compilation and must match the declared type. They can use compatible authority constants.

Defaults prepare the values used for evaluation. Keeper derives the signing bytes by canonicalizing the submitted `artifact.typed` object, without inserting those defaults. A consumer executing the signed JSON must use the same authority revision and default semantics. See [Typed signing bytes](../signing-and-authorities/arbitrary-and-typed.md#signing-bytes).

## JSON field names

A field name in Edict is an identifier. When the JSON uses another name, such as a URL, write it after the type with `as`:

```edict
struct Confirmation {
    thumbprint: Text as "x5t#S256"
}

input request {
    project: Text as "https://aws.amazon.com/tags/principal_tags/Project"
    confirmation: Confirmation?
    accessLevel: Integer as "access-level" = 1
}
```

The submitted JSON uses the name in quotes:

```json
{
  "https://aws.amazon.com/tags/principal_tags/Project": "billing",
  "confirmation": {"x5t#S256": "0kqLQm9mTrc"}
}
```

Rules, functions, and defaults use the declared name, such as `request.project`. PDP requests also contain the declared names, and structs declared inside a `pdp` block can't use `as`. Keeper signs the submitted JSON with its original names.

Once a field has a JSON name, its declared name is no longer accepted in JSON. Keeper rejects a request that contains `project` in this example. The name in quotes can't be blank, repeat another JSON name in the same record, or match a declared field name in that record. Names are compared exactly, including case. Fields of inputs supplied by a native intent can't be renamed.

## Authenticated caller

Every policy can read `caller` without declaring it. It works in rules and in functions, with any intent:

```edict
authority "refunds" {
    intent = "custom"
    version = "1"

    input request { amount: Integer }

    policy "refunds" {
        allow if (request.amount <= 10)
        allow if (request.amount <= 100 and caller.subject == "agent:refund-bot")
    }
}
```

| Field | Type | Value |
| --- | --- | --- |
| `caller.subject` | `Text` | Who requested the operation. For JWT authentication, the `sub` claim with the issuer's configured `subject-prefix` |
| `caller.issuer` | `Text?` | The issuer that authenticated the caller. For JWT authentication, the `iss` claim. `null` for the development token |

Keeper takes both values from the verified credential. The signed command can't supply or change them. Set a `subject-prefix` for each issuer when several issuers can use the same subjects, or check `caller.issuer` too.

Every participating peer verifies the forwarded credential and evaluates the policy with the same caller. An operation run with a [mandate](../../features/mandate/README.md) uses the subject and issuer of the credential that requested the mandate. A dry run uses the caller that requested the dry run. A policy that reads `caller` when no caller is authenticated fails with `UNAUTHENTICATED`. Policies that don't read it aren't affected.

An authority can use `caller` for its own constant, variable, parameter, contract, or PDP. Within the scope of that name, the authenticated caller isn't available. Fields, structs, and functions named `caller` don't hide it. The value isn't available to authority-level constants, because they are computed before a request arrives. Keeper rejects an input named `caller` in `custom` and `jwt.claims` authorities.

## Optional values in expressions

Use equality to test an optional value:

```edict
request.note == null
request.note == "priority"
```

A null guard narrows an immutable value for the expressions that follow it on the same execution path:

```edict
allow when {
    request.amount != null
    request.amount > 0
}
```

Guards also narrow values in `request.amount != null and request.amount > 0` and on the right side of `request.amount == null or request.amount > 0`. Guarded branches inside functions follow these rules too. A guard in one rule does not narrow another rule. Mutable variables and repeated map or list lookups are not narrowed. Bind a lookup to an immutable `let` before checking it.

Optional records follow the same rule: check the record against `null` before accessing its fields.

## Types provided by native intents

Native intents register simple type names for their input objects. Use `Transaction` for the current transaction, `Certificate` for X.509 and OpenSSH, or `Request`, `Payment`, `Checkout` and `Context` for payment inputs. The selected intent determines the fields. An EVM `Transaction` has a different schema from a Solana `Transaction`.

```edict
fn acceptableGas(tx: Transaction): Boolean {
    return tx.gasLimit <= 150000
}
```

This example requires an EVM intent. Call it inside the policy with `acceptableGas(transaction)`. Omitting the parameter annotation still allows the compiler to infer the type. User-defined structs cannot shadow a type provided by the intent.

Native collection elements have these registered types:

| Module | Element types |
| --- | --- |
| Bitcoin | `Input`, `Output` |
| XRP | `Payment` |
| TRON | `Contract` |
| Solana | `Instruction` |
| XLM | `Operation` |

A Bitcoin function can accept `items: List<Output>` and inspect each output's `amount`, `address`, `script` and `spendable` fields.

Native roots are supplied automatically. If an authority repeats an input declaration, use its registered type, such as `input transaction: Transaction`. A handwritten record must match the host schema.

## Lists and maps

Use a list when position or repeated values matter:

```edict
input request {
    recipients: List<Recipient>
}
```

Use a map when each value is named by a key supplied at runtime:

```edict
input request {
    recipients: Map<Text, Recipient>
}
```

An input such as `{"recipients":{"invoice-42":{"address":{"country":"AE"}}}}` matches this map type. Each recipient record is still closed. Map keys are always `Text`. Numeric-looking keys such as `"42"` remain text. `Map<Number, T>` and `Map<Boolean, T>` are rejected.

Maps may be nested, such as `Map<Text, Map<Text, Number>>`. Lists and optional values may be map values too. Declaring `input request: Map<Text, Number>` makes the entire submitted JSON object the map.

Read [Functions and collections](functions-and-collections.md#sorted-maps) for ordering, lookup, and iteration.

## Native input schemas

A native intent has inputs supplied by its decoder. Declaring a custom `request` does not replace the EVM transaction, Bitcoin outputs, or X.509 certificate fields. Contract and program declarations expose their decoded methods automatically, using the module's wire types. See [Native transaction policies](native-policies.md).
