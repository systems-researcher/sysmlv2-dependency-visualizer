package A {
    part def X;
}

package Consumer {
    import A::*;
    private import A::X;
    part p :> A::X;
}
