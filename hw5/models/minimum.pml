/* HW5: N=4, each input is chosen from 0..2, one process.
 * ready marks completed initialization; done marks successful termination.
 * Each loop iteration is one atomic model transition.
 * MUTATION=0: correct; 1: wrong result; 2: infinite loop. */
#ifndef MUTATION
#define MUTATION 0
#endif
#define N 4
#define PICK(v) if :: v = 0 :: v = 1 :: v = 2 fi
byte a[N];
byte i;
int result;
bool ready = false;
bool done = false;

active proctype algorithm() {
    PICK(a[0]); PICK(a[1]); PICK(a[2]); PICK(a[3]);
    
    atomic { result = a[0]; i = 1; ready = true; }
    do
    :: i < N -> atomic {
#if MUTATION == 2
        skip;
#elif MUTATION == 1
        result = 0;
#else
        if :: a[i] < result -> result = a[i] :: else -> skip fi;
#endif
#if MUTATION != 2
        i++;
#endif
    }
    :: i == N -> break
    od;
    done = true;
}

/* S1: index stays within the array traversal bounds. */
ltl index_bounds { [] (ready -> (i >= 0 && i <= N)) }
/* S2: result stays within its expected range. */
ltl result_bounds { [] (ready -> (result >= 0 && result <= 2)) }
/* S3: every completed execution has the correct result. */
ltl postcondition { [] (done -> ((result <= a[0] && result <= a[1] && result <= a[2] && result <= a[3]) && (result == a[0] || result == a[1] || result == a[2] || result == a[3]))) }
/* L1: every execution terminates. */
ltl termination { <> done }
/* L2: initialized computation eventually completes. */
ltl response { [] (ready -> <> done) }
