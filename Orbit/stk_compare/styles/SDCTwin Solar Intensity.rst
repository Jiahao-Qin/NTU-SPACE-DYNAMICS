stk.v.11.0

BEGIN ReportStyle
Name        SDCTwin Solar Intensity

BEGIN ClassId
    Class        Satellite
END ClassId

BEGIN Header
    StyleType        0
    Title        SDCTwin Solar Intensity
    Date        Yes
    Name        Yes
    DescShort        No
    DescLong        No
    YLog10        No
    Y2Log10        No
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
    Service        CalculateScalar
    Type        SDC_CMP_IlluminationPercent
    Element        Time
    SumAllowedMask        0
    SummaryOnly        No
    DataType        0
    UnitType        2
    Format        %.3f
    PropMask        0
    UseScenUnits        Yes
END Element

BEGIN Element
    Name        illumination_percent
    IsIndepVar        No
    IndepVarName        Time
    Title        illumination_percent
    NameInTitle        No
    Service        CalculateScalar
    Type        SDC_CMP_IlluminationPercent
    Element        Scalar
    SumAllowedMask        1543
    SummaryOnly        No
    DataType        0
    UnitType        6
    Format        %.9f
    PropMask        0
    UseScenUnits        Yes
END Element

BEGIN Element
    Name        irradiance_w_m2
    IsIndepVar        No
    IndepVarName        Time
    Title        irradiance_w_m2
    NameInTitle        No
    Service        CalculateScalar
    Type        SDC_CMP_Irradiance
    Element        Scalar
    SumAllowedMask        1543
    SummaryOnly        No
    DataType        0
    UnitType        6
    Format        %.9f
    PropMask        0
    UseScenUnits        Yes
END Element

BEGIN Element
    Name        unobstructed_irradiance_w_m2
    IsIndepVar        No
    IndepVarName        Time
    Title        unobstructed_irradiance_w_m2
    NameInTitle        No
    Service        CalculateScalar
    Type        SDC_CMP_UnobstructedIrradiance
    Element        Scalar
    SumAllowedMask        1543
    SummaryOnly        No
    DataType        0
    UnitType        6
    Format        %.9f
    PropMask        0
    UseScenUnits        Yes
END Element
END Line
END Section

BEGIN LineAnnotations
END LineAnnotations
END ReportStyle
