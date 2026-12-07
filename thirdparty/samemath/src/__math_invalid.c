#include "qm_libm.h"

double qm__math_invalid(double x)
{
	return (x - x) / (x - x);
}
