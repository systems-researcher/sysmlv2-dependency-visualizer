package RefUser {
    part p :> BasicLib::Wheel;
    part q :>> Outer::Inner::Bolt;
    action compute {
        attribute v = ComplexFunctions::rect(1.0, 0.0);
    }
    part Alice;
    action run {
        perform Alice::generateBits;
    }
    part w :> MissingPkg::Thing;
    expose BasicLib::Wheel;
}
