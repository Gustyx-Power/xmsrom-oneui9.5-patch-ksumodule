# POCO F5 charging protocol investigation

Research date: December 2, 2026. This investigation read public source and live
status only. No negotiation, charging-control, thermal or authentication value
was changed.

## Compatibility and observed operation

The official POCO F5 FAQ [1] lists QC 4, QC 3.0, QC 2.0, PD 3.0, PD 2.0 and
Mi-FC 2.0. It specifies charging up to 67 W and a compatible Xiaomi fast-charge
cable. These are product capabilities, not a promise for every adapter or ROM.

| Path | Evidence | Current validation |
| --- | --- | --- |
| QC/HVDCP | Official QC support; explicit driver categories [1–3] | HVDCP observed around 8.91–8.94 V |
| USB PD 2.0/3.0 | Official specification [1] | No active PD session captured with this adapter |
| PD PPS | Explicit verified and unverified PPS branches in reference drivers [2–3] | No active PD_PPS/APDO contract captured |
| Mi-FC 2.0 / Xiaomi 67 W capability | Official product specification and cable requirement [1] | Original 67 W adapter/cable unavailable; power not established |

PD 3.0 in the official list and a PPS code path do not by themselves certify
every PPS profile on the current ROM. The adapter's actual offers and negotiated
contract remain necessary evidence. The user's subsequent label photo identifies
a vivo FlashCharge 44 W adapter, with model read as V4440L0A0-EU; see below.

## User-supplied adapter identification

The label photo supplied on December 2 identifies vivo FlashCharge and lists:

| Printed output | Printed maximum |
| --- | --- |
| 5.0 V / 3.0 A | 15.0 W |
| 9.0 V / 2.0 A | 18.0 W |
| 11.0 V / 4.0 A maximum | 44.0 W maximum |

The model is read as V4440L0A0-EU. This corrects the earlier approximate 45 W
description. The photo does not establish authenticity or the attached cable's
capability, and the adapter-side connector is not visible clearly enough to
identify it from this image alone.

The official vivo 44 W product listings for Indonesia and India [6] independently
list 9 V / 2 A and 11 V / 4 A maximum. Their 5 V rating is 2 A, whereas this
unit's label reads 3 A; the photo remains the authority for this unit's printed
rating. Neither the inspected listings nor the photo specifies USB PD/PPS
support. Missing documentation alone does not prove that a protocol is absent.

The user's prior wall capture reports HVDCP around 8.91–8.94 V. Taking the photo
as identification of that adapter, the observed session is consistent with its
9 V / 2 A (18 W rated) output. This is an adapter-profile comparison, not a
measurement of 18 W delivered or proof that 18 W is an absolute ceiling for
every condition. The existing capture contains no demonstrated 11 V session,
PD_PPS contract or sustained delivered 33 W. The 44 W label and the phone's own
maximum capability do not establish interoperability at either maximum.

## Driver findings

The Xiaomi and Lineage reference tables classify ordinary PD, HVDCP2 and HVDCP3
as FAST=1 [2–3]. That value describes a category rather than one protocol or a
power measurement. Higher HVDCP variants have separate categories.

Both drivers explicitly classify unverified PD_PPS as FAST. Accordingly,
pd_verifed=0 does not establish that PD/PPS is unsupported. The verified PPS
branch uses APDO_MAX in the Xiaomi snapshot and POWER_MAX in the Lineage
snapshot; this difference prevents treating their policies as interchangeable.

In the inspected setter, authentic updates battery_auth and is separate from
PD verification [3]. An authentic value of 1 does not establish adapter PPS or
Mi-FC authentication. The adapter SVID getter is another separate remote field.

The QTI driver communicates with charger firmware on a remote subsystem over
PMIC GLINK [4]. Linux status and classification code expose that interface;
public board files do not fully describe the firmware's negotiation policy.

## Device tree and runtime alignment

The marble device tree inherits sm8450-common. The marble overlay uses the Ukee
base and the marble/common7475/common8475 include chain. The charger node in
cape.dtsi connects to the ADSP charging domain through PMIC GLINK [5].

Targeted reads of the live charger node agree with the marble/common source:
mi,support-soc-update is present, shutdown voltage is 3350, and the thermal
mitigation array contains 3000000, 1500000, 1000000 and 500000. Those thermal
values do not certify adapter current profiles or maximum watts. The unrelated
l9ds_charger.dtsi configuration was excluded from marble conclusions.

The current kernel identifies as 5.10.269-Palapa-prjkt+, with
CONFIG_QTI_BATTERY_CHARGER=m. The loaded qti_battery_charger_main module and
PMIC GLINK/UCSI infrastructure are present. Matching properties support the
architecture comparison; they do not establish an exact source/binary match.

The post-install wall capture records HVDCP, measured input near 8.9 V, direct
Health maxima of 1,300,000 microamps / 9,000,000 microvolts, and Samsung's basic
HV flag under Enforcing SELinux. Unplug clears the maxima and HV flag. These are
short observations at 84% battery, not a sustained maximum-power test.

The later PC USB session is separate: it reports active SDP around 5 V/0.5 A.
PD/PD_PPS elsewhere in the USB type list are advertised possibilities, not the
active value. power_max and apdo_max still read 33 in that PC session; those
scalars alone therefore do not establish delivered 33 W or an APDO contract.

## Immutable references

Snapshot pins were collected from lineage-24.0; dependency files do not lock
them into a single build manifest. Xiaomi source is from marble-s-oss.

| Repository | Commit |
| --- | --- |
| MiCode/Xiaomi_Kernel_OpenSource | 48952ed36228217531482b39d5bef13e7fd808ec |
| LineageOS/android_device_xiaomi_marble | 4a7dfc0fc8b08aac6cecf2a9e76324228d1f006d |
| LineageOS/android_device_xiaomi_sm8450-common | 33f0909382e704caef2f0baa9953fb8ff0a7de4a |
| LineageOS/android_kernel_xiaomi_sm8450 | eff4b40407a1b6f1b1ab84554cbb540bcb495175 |
| LineageOS/android_kernel_xiaomi_sm8450-devicetrees | c9b7710c736ecc5f6bc444f73c4b3885e0c4a9a3 |
| LineageOS/android_kernel_xiaomi_sm8450-modules | 3b30ba7df6608c97c0ba2d55d679a6b5987c4c66 |

1. POCO F5 FAQ: `https://www.mi.com/global/support/faq/details/KA-13661/`
2. Xiaomi driver, category table lines 1433–1467 and PPS logic 1499–1533:
   `https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/48952ed36228217531482b39d5bef13e7fd808ec/drivers/power/supply/qti_battery_charger.c`
3. Lineage category table lines 214–247, PPS logic 292–317 and authentication
   setter 701–715:
   `https://github.com/LineageOS/android_kernel_xiaomi_sm8450/blob/eff4b40407a1b6f1b1ab84554cbb540bcb495175/drivers/power/supply/qti_battery_charger_xiaomi.c`
4. QTI firmware boundary, lines 437–448:
   `https://github.com/LineageOS/android_kernel_xiaomi_sm8450/blob/eff4b40407a1b6f1b1ab84554cbb540bcb495175/drivers/power/supply/Kconfig`
5. Device tree source root; cape.dtsi lines 1338–1351, marble-sm7475.dtsi
   lines 537–540 and xiaomi-sm7475-common.dtsi lines 53–56:
   `https://github.com/LineageOS/android_kernel_xiaomi_sm8450-devicetrees/tree/c9b7710c736ecc5f6bc444f73c4b3885e0c4a9a3/qcom`
6. Official vivo 44 W product listings for Indonesia and India:
   `https://shop.vivo.com/id/product/2014?skuId=8037`
   `https://shop.vivo.com/in/product/10200`

## Remaining adapter-specific evidence

The adapter identity and printed profiles are now supplied by the user's photo.
Cable type/capability and the adapter port used remain unconfirmed. A PD/PPS
compatibility claim needs an actual PD/PPS negotiation capture. A delivered-power
claim additionally needs suitable battery conditions and power evidence. No
Samsung higher-tier enum should be inferred from HVDCP or the advertised adapter
wattage alone.
