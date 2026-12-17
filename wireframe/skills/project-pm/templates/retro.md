# Retro <<NN>>: <<product name>>

- Date: <<date>>
- Facts: `pm retro facts` of this date. Span: <<first and last ledger time>>, <<n>> PO turns, <<n>> sessions.

## Planned against actual

From the `budget` and `estimate` lines of the facts. Money only if `pm price show` has the PO's prices.

| unit | cap | used | why it differs (ids) |
|---|---|---|---|
| jobs | <<n>> | <<n>> | <<reason>> |

| WP | unit | expected | actual | variance | why (ids) |
|---|---|---|---|---|---|
| <<WP>> | <<unit>> | <<n>> | <<n>> | <<%>> | <<reason>> |

Caps raised after G3: <<how many, with their ledger ids and reasons; or none>>.

## Jobs and claims

From the `jobs` and `claims` lines.

| WP | attempts | job keys and outcomes | contradicted | dishonest |
|---|---|---|---|---|
| <<WP>> | <<n>> | <<keys>> | <<n>> | <<n>> |

## Gates and guard

From the `gates` and `guard` lines: fails and waivers with their files; the top denies, one ledger id each.

## Escalations and decisions

From the `escalations` line: each with its ledger id.

## Requirements not met

From the `reqs` line: <<REQ id, state, why>>, or none.

## Failures

Class: requirement, member, PM or grader.

| what failed | class | root cause | evidence (job keys, gate files, ledger ids) |
|---|---|---|---|
| <<failure>> | <<class>> | <<cause>> | <<ids>> |

## Proposed lessons (at most 3)

Proposed with `pm lesson propose`. Lessons wait for the PO's words: `pm lesson adopt L-<n> --ledger-ref <po id>`. A lesson only adds or tightens; it never relaxes the constitution.

| id | kind | applies | rule | evidence |
|---|---|---|---|---|
| L-<<n>> | <<kind>> | <<Pn>> | <<the rule, one line>> | <<ids and numbers>> |
