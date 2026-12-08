#include "qm_libm.h"

double qm__math_uflow(uint32_t sign)
{
	return qm__math_xflow(sign, 0x1p-767);
}
