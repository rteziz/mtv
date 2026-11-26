/* Transfer of the synchronous NuSMV model from slide 14.
 * s: sent, r: received, loss: environment blocks delivery.
 * Bounds 0..3; loss initially unconstrained, no fairness.
 * ready hides initialization only. Local choices do not alter s/r/loss.
 * d_step commits one synchronous transition; r uses OLD s and loss.
 */
byte s = 0;
byte r = 0;
bool loss;
bool ready = false;

active proctype channel() {
    byte next_s;
    bool next_loss;
    atomic {
        if :: loss = false :: loss = true fi;
        ready = true;
    }
    do
    :: atomic {
        if
        :: next_s = s
        :: s < 3 -> next_s = s + 1
        fi;
        if :: next_loss = false :: next_loss = true fi;
        d_step {
            if
            :: s > r && !loss -> r = r + 1
            :: else -> skip
            fi;
            s = next_s;
            loss = next_loss;
        }
    }
    od
}

/* S1: received never exceeds sent. */
ltl receive_le_send { [] (ready -> r <= s) }
/* S2: at most two outstanding messages, as claimed on slide 15. */
ltl buffer_bound { [] (ready -> s - r <= 2) }
/* S3: counter ranges; added to give three safety properties. */
ltl counter_bounds { [] (ready -> (s <= 3 && r <= 3)) }
/* L1: after the last send, delivery eventually completes. */
ltl response { [] ((ready && s == 3) -> <> (r == 3)) }
/* L2: complete delivery occurs infinitely often. */
ltl complete_delivery { [] <> (ready && r == 3) }
