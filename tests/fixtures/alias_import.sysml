//* This note block mentions package FakePkg and import FakePkg::*;
   It spans lines and must not parse. */
package AliasLib {
    part def RealSignal;
    alias ShortSignal for RealSignal;
    alias QuickSignal RealSignal;
    import all BasicLib;
    import SingleMember;
}

// line comment with package CommentPkg { must not parse
