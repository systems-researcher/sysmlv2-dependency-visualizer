package CycleA {
    private import CycleB::*;
}

package CycleB {
    private import CycleC::*;
}

package CycleC {
    private import CycleA::*;
    private import CycleC::*;
}
