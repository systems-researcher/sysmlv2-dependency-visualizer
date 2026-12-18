# Dependencies (package level)

| metric | value |
|---|---|
| files scanned | 35 |
| packages found | 51 |
| nodes | 73 |
| edges | 113 |
| unresolved targets | 15 |

```mermaid
graph LR
    n0["Actions"]
    n1["CollectionFunctions"]
    n2["ComplexFunctions"]
    n3["ControlFunctions"]
    n4["ISQ"]
    n5["IntegerFunctions"]
    n6["Metaobjects"]
    n7["ModelingMetadata"]
    n8["RealFunctions"]
    n9["SI"]
    n10["ScalarValues"]
    n11["SequenceFunctions"]
    n12["SysML"]
    n13["TrigFunctions"]
    n14["VectorValues"]
    n15["Views"]
    n16["<unpackaged>"]
    n17["BB84_Protocol"]
    n18["CommonInstruments"]
    n19["ComplexLinearAlgebra"]
    n20["ConventionalClassicalInterface"]
    n21["DirectCapacitiveCoupling"]
    n22["E91_Protocol"]
    n23["Enumerations"]
    n24["Example"]
    n25["Extensions"]
    n26["FunctionalElements"]
    n27["LinksAndPorts"]
    n28["LogicalEntities"]
    n29["Logical_BB84"]
    n30["Modelling"]
    n31["LogicalqkdNetwork"]
    n32["QKDNcontrolLayer"]
    n33["QKDNmanagementLayer"]
    n34["keyManagementLayer"]
    n35["quantumLayer"]
    n36["PhysicalqkdNetwork"]
    n37["Ontology"]
    n38["OperationalStates"]
    n39["Operations"]
    n40["Operators"]
    n41["Overview"]
    n42["Parameters"]
    n43["QKDNetwork"]
    n44["QKD_BB84_Physical_Experiment"]
    n45["QKD_Kit"]
    n46["QMetadata"]
    n47["QStates"]
    n48["QSysML"]
    n49["BlackBox"]
    n50["CatBox"]
    n51["ClassicalCore"]
    n52["QComms"]
    n53["QuantumCore"]
    n54["WhitekBox"]
    n55["QuantumComputing"]
    n56["actions"]
    n57["logicalLayerDefinitions"]
    n58["physicalLayerDefinitions"]
    n59["quantumOperationDefinitions"]
    n60["QuantumComputingBase"]
    n61["SignalsAndData"]
    n62["SuperconductingCommon"]
    n63["SuperconductiveQubit"]
    n64["Transmon"]
    n65["TransmonGateOperations"]
    n66["Utility"]
    n67["quantumViews"]
    n68["ComplexLinearAlgebraFunctions"]
    n69["DS_Views"]
    n70["QuantumOperatorsCollection"]
    n71["QuantumStatesCollection"]
    n72["QuantumSystemsBase"]
    n16 --> n31
    n16 --> n69
    n17 --> n48
    n18 --> n4
    n18 --> n9
    n18 --> n58
    n19 --> n3
    n19 --> n10
    n19 --> n11
    n19 --> n14
    n19 --> n37
    n19 --> n66
    n20 --> n4
    n20 --> n9
    n20 --> n18
    n20 --> n58
    n20 --> n62
    n21 --> n4
    n21 --> n9
    n21 --> n63
    n22 --> n48
    n24 --> n2
    n24 --> n8
    n24 --> n10
    n24 --> n13
    n24 --> n68
    n24 --> n70
    n24 --> n71
    n24 --> n72
    n25 --> n7
    n25 --> n10
    n25 --> n12
    n26 --> n11
    n26 --> n61
    n27 --> n28
    n27 --> n61
    n28 --> n26
    n28 --> n27
    n29 --> n48
    n31 --> n27
    n31 --> n28
    n37 --> n3
    n37 --> n10
    n37 --> n11
    n37 --> n19
    n37 --> n66
    n39 --> n3
    n39 --> n5
    n39 --> n10
    n39 --> n11
    n39 --> n19
    n39 --> n37
    n39 --> n40
    n39 --> n66
    n40 --> n2
    n40 --> n8
    n40 --> n10
    n40 --> n13
    n40 --> n19
    n40 --> n66
    n41 --> n69
    n43 --> n26
    n43 --> n27
    n43 --> n28
    n44 --> n0
    n44 --> n10
    n44 --> n48
    n44 --> n49
    n45 --> n48
    n45 --> n69
    n46 --> n6
    n46 --> n12
    n46 --> n66
    n47 --> n2
    n47 --> n8
    n47 --> n19
    n47 --> n37
    n47 --> n66
    n48 --> n4
    n48 --> n9
    n48 --> n10
    n48 --> n12
    n48 --> n14
    n49 --> n69
    n50 --> n69
    n54 --> n69
    n55 --> n1
    n55 --> n10
    n59 --> n58
    n59 --> n68
    n59 --> n72
    n61 --> n23
    n61 --> n42
    n62 --> n4
    n62 --> n9
    n62 --> n18
    n62 --> n58
    n63 --> n4
    n63 --> n9
    n64 --> n4
    n64 --> n9
    n64 --> n63
    n65 --> n10
    n65 --> n13
    n65 --> n59
    n65 --> n72
    n66 --> n5
    n66 --> n10
    n66 --> n11
    n66 --> n19
    n66 --> n37
    n67 --> n15
    n67 --> n69
    classDef cycle fill:#fdd,stroke:#c00;
    class n19,n27,n28,n37,n66 cycle;
    classDef external stroke-dasharray:5 5;
    class n0,n1,n10,n11,n12,n13,n14,n15,n2,n3,n4,n5,n6,n7,n8,n9 external;
```

## Cycles
- ComplexLinearAlgebra
- LinksAndPorts
- LogicalEntities
- Ontology
- Utility
