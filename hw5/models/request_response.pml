/* Exact P09 graph: s0->s1; s1->s1 or s2; s2->s0; s3->s3.
 * Initial s0. No fairness. MUTATION=1 removes only s1->s1.
 * pending is a history monitor: request seen since last idle state.
 * Each atomic branch represents one graph edge. */
#ifndef MUTATION
#define MUTATION 0
#endif
#define idle (state == 0)
#define req (state == 1)
#define ack (state == 2)
#define error (state == 3)
byte state = 0;
bool pending = false;
active proctype protocol() {
    do
    :: atomic { idle -> state = 1; pending = true; }
#if MUTATION == 0
    :: atomic { req -> state = 1; }
#endif
    :: atomic { req -> state = 2; }
    :: atomic { ack -> state = 0; pending = false; }
    :: atomic { error -> state = 3; }
    od
}
/* S1: error is never reached from the initial state. */
ltl no_error { [] !error }
/* S2: an answer requires a preceding request in this round. */
ltl answer_after_request { [] (ack -> pending) }
/* S3: idle state cannot contain an outstanding request. */
ltl idle_is_clear { [] (idle -> !pending) }
/* L1: each request eventually receives an answer. */
ltl response { [] (req -> <> ack) }
/* L2: answers occur infinitely often. */
ltl recurring_answers { [] <> ack }
