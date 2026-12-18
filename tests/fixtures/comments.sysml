package CommentTest {
    // package LineComment { must not parse
    /* package BlockComment { must not parse; import BlockPkg::*; } */
    doc /* package DocPkg { must not parse } */
    part def Real {
        attribute label = "package StringPkg { import StringPkg::*; }";
    }
}
