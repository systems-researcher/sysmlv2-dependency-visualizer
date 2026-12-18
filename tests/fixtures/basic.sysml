package BasicLib {
    part def Wheel;
}

library package StdUser {
    private import ScalarValues::*;
    public import ISQ::**;
    import all SysML;
}

package UsesBasic {
    private import BasicLib::Wheel;
    import BasicLib::*;
    import BasicLib::**;
}
