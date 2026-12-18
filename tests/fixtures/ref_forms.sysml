// Reference forms from the Pilot checkout, reduced to small synthetic cases.
package RfLib {
    part def Thing;
    package Sub {
        part def Deep;
    }
}

package RfOther {
    part def Item;
}

// SimpleVehicleModel.sysml:390 typing colon with no space.
package RfNoSpace {
    part a :RfLib::Thing;
}

// Single-segment wildcard outside an import, SKILL.md `expose`.
package RfSingle {
    expose RfOther::**;
    expose RfLib::*;
}

// Scoping.kerml:35 global qualification.
package RfGlobal {
    part g : $::RfOther::Item;
}

// Wildcard after two segments targets the two segments, not the parent.
package RfTail {
    expose RfLib::Sub::*;
}
