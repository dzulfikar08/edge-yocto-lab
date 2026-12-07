#!/usr/bin/env python3
"""Apply the CTU CAN FD fault-confinement change to hw/net/can/ctucan_core.c.

Usage: edit_ctucan.py <path to ctucan_core.c>
"""
import sys

path = sys.argv[1]
src = open(path).read()


def sub(old, new):
    global src
    if src.count(old) != 1:
        sys.exit(f"pattern found {src.count(old)} times: {old[:60]!r}")
    src = src.replace(old, new)


sub("""void ctucan_hardware_reset(CtuCanCoreState *s)
{""", """/*
 * Fault confinement. While SETTINGS[ENA] is 0 the CAN core is held in reset:
 * the node is bus-off and both error counters are zero. After the core is
 * enabled it integrates to the bus and, coming from bus-off, becomes
 * error-active, clears REC and TEC and raises FCSI. The model has no bit
 * timing, so integration completes at once, and it never sees bus errors,
 * so the node stays error-active until it is disabled or reset.
 */
static void ctucan_fault_confinement_reset(CtuCanCoreState *s)
{
    s->ewl_erp_fault_state.s.era = 0;
    s->ewl_erp_fault_state.s.erp = 0;
    s->ewl_erp_fault_state.s.bof = 1;
    s->rec_tec.u32 = 0;
}

static void ctucan_set_err_active(CtuCanCoreState *s)
{
    union ctu_can_fd_int_stat int_stat;

    s->ewl_erp_fault_state.s.era = 1;
    s->ewl_erp_fault_state.s.erp = 0;
    s->ewl_erp_fault_state.s.bof = 0;
    s->rec_tec.u32 = 0;

    int_stat.u32 = 0;
    int_stat.s.fcsi = 1;
    s->int_stat.u32 |= int_stat.u32 & ~s->int_mask.u32;
}

void ctucan_hardware_reset(CtuCanCoreState *s)
{""")

sub("""    s->rx_fr_ctr.u32 = 0;
    s->tx_fr_ctr.u32 = 0;
""", """    s->rx_fr_ctr.u32 = 0;
    s->tx_fr_ctr.u32 = 0;

    s->ewl_erp_fault_state.u32 = 0;
    s->ewl_erp_fault_state.s.ew_limit = 96;
    s->ewl_erp_fault_state.s.erp_limit = 128;
    ctucan_fault_confinement_reset(s);
""")

sub("""        case CTU_CAN_FD_MODE:
            s->mode_settings.u32 = (uint32_t)val;
            if (s->mode_settings.s.rst) {
                ctucan_hardware_reset(s);
                s->mode_settings.s.rst = 0;
            }
            break;
""", """        case CTU_CAN_FD_MODE:
        {
            bool was_enabled = s->mode_settings.s.ena;

            s->mode_settings.u32 = (uint32_t)val;
            if (s->mode_settings.s.rst) {
                ctucan_hardware_reset(s);
                s->mode_settings.s.rst = 0;
            }
            if (!was_enabled && s->mode_settings.s.ena) {
                ctucan_set_err_active(s);
            } else if (was_enabled && !s->mode_settings.s.ena) {
                ctucan_fault_confinement_reset(s);
            }
            break;
        }
""")

sub("""    case CTU_CAN_FD_TX_STATUS:
        val = s->tx_status.u32;
        break;
""", """    case CTU_CAN_FD_EWL:
        val = s->ewl_erp_fault_state.u32;
        break;
    case CTU_CAN_FD_REC:
        val = s->rec_tec.u32;
        break;
    case CTU_CAN_FD_TX_STATUS:
        val = s->tx_status.u32;
        break;
""")

open(path, "w").write(src)
