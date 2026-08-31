stk.v.11.0

BEGIN ReportStyle
Name        SDCTwin Apparent Sun J2000

BEGIN ClassId
    Class        Satellite
END ClassId

BEGIN Header
    StyleType        0
    Title        SDCTwin Apparent Sun J2000
    Date        Yes
    Name        Yes
    NumAnnotations        3
    AnnotationRotation        1
    BackgroundColor        #ffffff
    ForegroundColor        #000000
    ViewableDuration        3600.000000

BEGIN PostProcessor
    Destination    0
    Use    0
    Destination    1
    Use    0
    Destination    2
    Use    0
    Destination    3
    Use    0
END PostProcessor
    NumSections        1
END Header

BEGIN Section
    Name        Section 1
    ClassName        Satellite
    NameInTitle        No
    ExpandMethod        0
    PropMask        2
    Granularity        60.000000
    ShowIntervals        No
    NumIntervals        0
    NumLines        1

BEGIN Line
    NumElements        4

BEGIN Element
    Name        time_utc
    IsIndepVar        Yes
    IndepVarName        Time
    Title        time_utc
    NameInTitle        No
    Service        CalculateVector
    Type        SDC_CMP_ApparentSun
    Element        Time
    SumAllowedMask        0
    SummaryOnly        No
    DataType        0
    UnitType        2
    PropMask        0
    UseScenUnits        Yes
END Element

BEGIN Element
    Name        x
    IsIndepVar        No
    IndepVarName        Time
    Title        x
    NameInTitle        No
    Service        CalculateVector
    Type        SDC_CMP_ApparentSun
    Element        Cartesian.X
    SumAllowedMask        1543
    SummaryOnly        No
    DataType        0
    UnitType        0
    Format        %.9f
    PropMask        0
    UseScenUnits        Yes
END Element

BEGIN Element
    Name        y
    IsIndepVar        No
    IndepVarName        Time
    Title        y
    NameInTitle        No
    Service        CalculateVector
    Type        SDC_CMP_ApparentSun
    Element        Cartesian.Y
    SumAllowedMask        1543
    SummaryOnly        No
    DataType        0
    UnitType        0
    Format        %.9f
    PropMask        0
    UseScenUnits        Yes
END Element

BEGIN Element
    Name        z
    IsIndepVar        No
    IndepVarName        Time
    Title        z
    NameInTitle        No
    Service        CalculateVector
    Type        SDC_CMP_ApparentSun
    Element        Cartesian.Z
    SumAllowedMask        1543
    SummaryOnly        No
    DataType        0
    UnitType        0
    Format        %.9f
    PropMask        0
    UseScenUnits        Yes
END Element
END Line
END Section

BEGIN LineAnnotations
END LineAnnotations
END ReportStyle
