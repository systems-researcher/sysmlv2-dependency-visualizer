package Q {
    package R {
        part def S;
    }
}

package P {
    alias F Q::R;
    part x :> F::S;
}
