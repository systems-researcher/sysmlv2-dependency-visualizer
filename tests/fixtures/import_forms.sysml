// Import forms from the Pilot checkout, reduced to small synthetic cases.
package ImpDefs {
    part def Thing;
}

package ImpScalars {
    part def Integer;
}

package ImpAnn {
    part def Marker;
}

package ImpNested {
    package Inner {
        part def Deep;
    }
}

// 1a-Parts Tree.sysml:27 and 15_10-Primitive Data Types.sysml:8
package ImpBody {
    private import ImpDefs::* {
        /* A body holds annotations only. ImpAnn::Marker here is no edge. */
        @ImpAnn::Marker;
    }
    private import ImpScalars::Integer {
        doc
        /* The unqualified Integer is signed. */
    }
}

// ImportTest.sysml:5
package ImpChain {
    private import ImpNested::*::**;
}

// Filtering.kerml:34-36
package ImpFilter {
    private import ImpAnn::**[@Structure]
        [(as ImpAnn::Marker).approved and
         (as ImpAnn::Marker).level > 1];
}

package ImpProtected {
    protected import ImpDefs::*;
    public import ImpScalars::*;
}
