/*
 *  Copyright (c) 2026 Jeremy HU <jeremy-at-dust3d dot org>. All rights reserved.
 *  Modifications Copyright (C) 2026 Quadami contributors, GPL-3.0-or-later (see LICENSE).
 *
 *  Permission is hereby granted, free of charge, to any person obtaining a copy
 *  of this software and associated documentation files (the "Software"), to deal
 *  in the Software without restriction, including without limitation the rights
 *  to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 *  copies of the Software, and to permit persons to whom the Software is
 *  furnished to do so, subject to the following conditions:
 *
 *  The above copyright notice and this permission notice shall be included in all
 *  copies or substantial portions of the Software.
 *
 *  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 *  IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 *  FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 *  AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 *  LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 *  OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 *  SOFTWARE.
 */
#include <AutoRemesher/ConstrainedLeastSquares>
#include <AutoRemesher/MixedIntegerLeastSquares>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <map>
#include <string>

namespace AutoRemesher {
namespace {
    const size_t noIndex = std::numeric_limits<size_t>::max();
    const double dropTolerance = 1e-10;
    // Greedy rounding schedule, see fixNextBatch().
    const size_t roundingBatches = 10;
    const double nearlyIntegral = 1e-3;
    // See eliminationOverBudget().
    const size_t maximumEliminationFill = 64;
}

MixedIntegerLeastSquares::MixedIntegerLeastSquares(size_t size)
    : m_size(size)
    , m_pass(0)
    , m_kernelSize(0)
    , m_m0(size)
    , m_period(size, 0)
    , m_initialPeriod(size, 0)
    , m_constraintStart(1, 0)
{
    for (size_t i = 0; i < size; ++i)
        m_m0[i] = i;
}

MixedIntegerLeastSquares::~MixedIntegerLeastSquares() = default;

void MixedIntegerLeastSquares::normalize(std::vector<Coeff>* row)
{
    std::sort(row->begin(), row->end(), [](const Coeff& a, const Coeff& b) { return a.index < b.index; });
    size_t out = 0;
    for (size_t i = 0; i < row->size();) {
        size_t j = i + 1;
        double a = (*row)[i].a;
        while (j < row->size() && (*row)[j].index == (*row)[i].index)
            a += (*row)[j++].a;
        if (std::fabs(a) > dropTolerance)
            (*row)[out++] = { (*row)[i].index, a };
        i = j;
    }
    row->resize(out);
}

void MixedIntegerLeastSquares::add(std::vector<Coeff>* row, size_t index, double a)
{
    if (std::fabs(a) < 1e-14)
        return;
    auto it = std::lower_bound(row->begin(), row->end(), index, [](const Coeff& c, size_t i) { return c.index < i; });
    if (it != row->end() && it->index == index) {
        it->a += a;
        if (std::fabs(it->a) < dropTolerance)
            row->erase(it);
    } else
        row->insert(it, { index, a });
}

void MixedIntegerLeastSquares::axpy(std::vector<Coeff>* row, const std::vector<Coeff>& source, double factor)
{
    if (source.empty() || 0.0 == factor)
        return;
    m_merged.clear();
    m_merged.reserve(row->size() + source.size());
    size_t i = 0, j = 0;
    while (i < row->size() && j < source.size()) {
        if ((*row)[i].index < source[j].index) {
            m_merged.push_back((*row)[i++]);
        } else if (source[j].index < (*row)[i].index) {
            const double a = factor * source[j].a;
            if (std::fabs(a) >= 1e-14)
                m_merged.push_back({ source[j].index, a });
            ++j;
        } else {
            const double contribution = factor * source[j].a;
            const double a = (*row)[i].a + contribution;
            if (std::fabs(contribution) < 1e-14)
                m_merged.push_back((*row)[i]);
            else if (std::fabs(a) >= dropTolerance)
                m_merged.push_back({ (*row)[i].index, a });
            ++i;
            ++j;
        }
    }
    while (i < row->size())
        m_merged.push_back((*row)[i++]);
    while (j < source.size()) {
        const double a = factor * source[j].a;
        if (std::fabs(a) >= 1e-14)
            m_merged.push_back({ source[j].index, a });
        ++j;
    }
    row->swap(m_merged);
}

std::vector<MixedIntegerLeastSquares::Coeff> MixedIntegerLeastSquares::multiply(const std::vector<Coeff>& row, const SparseMatrix& m) const
{
    if (m_scatter.size() < m.rows.size())
        m_scatter.assign(m.rows.size(), 0.0);
    m_touched.clear();
    for (const Coeff& c : row) {
        if (c.index >= m.rows.size())
            continue;
        for (const Coeff& b : m.rows[c.index]) {
            if (0.0 == m_scatter[b.index])
                m_touched.push_back(b.index);
            m_scatter[b.index] += c.a * b.a;
        }
    }
    std::sort(m_touched.begin(), m_touched.end());
    std::vector<Coeff> out;
    out.reserve(m_touched.size());
    for (size_t index : m_touched) {
        const double a = m_scatter[index];
        m_scatter[index] = 0.0;
        if (std::fabs(a) > dropTolerance)
            out.push_back({ index, a });
    }
    return out;
}

void MixedIntegerLeastSquares::setVariablePeriod(size_t variable, int period)
{
    if (variable < m_period.size()) {
        m_period[variable] = std::max(0, period);
        m_initialPeriod[variable] = std::max(0, period);
    }
}

void MixedIntegerLeastSquares::setVariableLowerBound(size_t variable, double bound)
{
    if (variable >= m_size)
        return;
    if (m_initialLower.empty())
        m_initialLower.assign(m_size, std::numeric_limits<double>::quiet_NaN());
    m_initialLower[variable] = bound;
}

void MixedIntegerLeastSquares::setVariableKept(size_t variable)
{
    if (variable >= m_size)
        return;
    if (m_initialKeep.empty())
        m_initialKeep.assign(m_size, 0);
    m_initialKeep[variable] = 1;
}

void MixedIntegerLeastSquares::recordConstraint()
{
    normalize(&m_constraintScratch);
    if (m_constraintScratch.empty())
        return;
    m_constraintData.insert(m_constraintData.end(), m_constraintScratch.begin(), m_constraintScratch.end());
    m_constraintStart.push_back(m_constraintData.size());
}

void MixedIntegerLeastSquares::addConstraint(const std::vector<std::pair<size_t, double>>& row)
{
    m_constraintScratch.clear();
    for (const auto& c : row)
        if (c.first < m_size && c.second != 0.0)
            m_constraintScratch.push_back({ c.first, c.second });
    recordConstraint();
}

void MixedIntegerLeastSquares::addConstraint(size_t a, double ca)
{
    m_constraintScratch.clear();
    if (a < m_size && 0.0 != ca)
        m_constraintScratch.push_back({ a, ca });
    recordConstraint();
}

void MixedIntegerLeastSquares::addConstraint(size_t a, double ca, size_t b, double cb)
{
    m_constraintScratch.clear();
    if (a < m_size && 0.0 != ca)
        m_constraintScratch.push_back({ a, ca });
    if (b < m_size && 0.0 != cb)
        m_constraintScratch.push_back({ b, cb });
    recordConstraint();
}

void MixedIntegerLeastSquares::addConstraint(size_t a, double ca, size_t b, double cb, size_t c, double cc)
{
    m_constraintScratch.clear();
    if (a < m_size && 0.0 != ca)
        m_constraintScratch.push_back({ a, ca });
    if (b < m_size && 0.0 != cb)
        m_constraintScratch.push_back({ b, cb });
    if (c < m_size && 0.0 != cc)
        m_constraintScratch.push_back({ c, cc });
    recordConstraint();
}

size_t MixedIntegerLeastSquares::recordedConstraintCount() const
{
    return m_constraintStart.size() - 1;
}

const std::vector<MixedIntegerLeastSquares::Coeff>& MixedIntegerLeastSquares::recordedConstraint(size_t index) const
{
    m_rowScratch.assign(m_constraintData.begin() + m_constraintStart[index],
        m_constraintData.begin() + m_constraintStart[index + 1]);
    return m_rowScratch;
}

void MixedIntegerLeastSquares::finalizeConstraints()
{
    if (m_pass != 0)
        return;
    const size_t count = recordedConstraintCount();
    const auto termCount = [this](size_t index) { return m_constraintStart[index + 1] - m_constraintStart[index]; };
    // Pass 0 takes the single-term constraints, pass 1 the others, each in
    // the order they were added.
    for (size_t index = 0; index < count; ++index)
        if (1 == termCount(index))
            processConstraint(recordedConstraint(index));
    endPass(0);
    for (size_t index = 0; index < count; ++index)
        if (1 < termCount(index))
            processConstraint(recordedConstraint(index));
    endPass(1);
    for (size_t index = 0; index < count; ++index)
        processConstraint(recordedConstraint(index));
    endPass(2);
    if (m_eliminationOverBudget)
        return;
    for (size_t index = 0; index < count; ++index)
        if (!processConstraint(recordedConstraint(index)))
            ++m_droppedConstraintCount;
    endPass(3);
    // Kept until constraintResidual(); drop the slack of their growth.
    m_constraintData.shrink_to_fit();
    m_constraintStart.shrink_to_fit();

    buildKernel();

    // A bounded variable the elimination left as a kernel variable of its
    // own carries its bound there.
    m_lower.assign(m_kernelSize, -std::numeric_limits<double>::infinity());
    for (size_t i = 0; i < m_initialLower.size(); ++i) {
        if (std::isnan(m_initialLower[i]))
            continue;
        const std::vector<Coeff>& terms = kernelLine(i);
        if (1 == terms.size() && std::fabs(terms[0].a - 1.0) < 1e-9 && m_period[terms[0].index] > 0) {
            m_lower[terms[0].index] = std::max(m_lower[terms[0].index], m_initialLower[i]);
            ++m_boundedKernelVariables;
        }
    }

    m_reducedEnergy.clear();
    m_reducedEnergy.reserve(m_energy.size());
    for (const Row& energy : m_energy) {
        Row reducedEnergy;
        reducedEnergy.rhs = energy.rhs;
        reducedEnergy.weight = energy.weight;
        for (const Coeff& coefficient : energy.coefficients)
            axpy(&reducedEnergy.coefficients, kernelLine(coefficient.index), coefficient.a);
        if (!reducedEnergy.coefficients.empty())
            m_reducedEnergy.push_back(std::move(reducedEnergy));
    }
    m_energy.clear();
    m_energy.shrink_to_fit();
}

void MixedIntegerLeastSquares::buildKernel()
{
    m_kernel.rows.resize(m_size);
    for (size_t i = 0; i < m_size; ++i)
        m_kernel.rows[i] = line(i);
    m_kernelBuilt = true;
}

const std::vector<MixedIntegerLeastSquares::Coeff>& MixedIntegerLeastSquares::kernelLine(size_t i) const
{
    static const std::vector<Coeff> empty;
    if (!m_kernelBuilt || i >= m_kernel.rows.size())
        return empty;
    return m_kernel.rows[i];
}

void MixedIntegerLeastSquares::beginConstraint() { m_pendingConstraint.clear(); }

void MixedIntegerLeastSquares::addConstraintCoefficient(size_t variable, double coefficient)
{
    if (variable < m_size && coefficient != 0.0)
        m_pendingConstraint.push_back({ variable, coefficient });
}

bool MixedIntegerLeastSquares::endConstraint()
{
    normalize(&m_pendingConstraint);
    return processConstraint(m_pendingConstraint);
}

std::vector<MixedIntegerLeastSquares::Coeff> MixedIntegerLeastSquares::throughM0(const std::vector<Coeff>& r) const
{
    std::vector<Coeff> out;
    out.reserve(r.size());
    for (const Coeff& c : r)
        if (m_m0[c.index] != noIndex)
            out.push_back({ m_m0[c.index], c.a });
    return out;
}

std::vector<MixedIntegerLeastSquares::Coeff> MixedIntegerLeastSquares::throughM1(const std::vector<Coeff>& r) const
{
    std::vector<Coeff> out;
    out.reserve(r.size());
    for (const Coeff& c : r)
        out.push_back({ m_m1[c.index].index, c.a * m_m1[c.index].a });
    normalize(&out);
    return out;
}

void MixedIntegerLeastSquares::finalizeM0()
{
    size_t n = 0;
    for (size_t i = 0; i < m_m0.size(); ++i)
        if (m_m0[i] != noIndex) {
            m_period[n] = m_period[i];
            m_m0[i] = n++;
        }
    m_period.resize(n);
    m_m1.resize(n);
    for (size_t i = 0; i < n; ++i)
        m_m1[i] = { i, 1.0 };
}

void MixedIntegerLeastSquares::finalizeM1()
{
    for (size_t i = 0; i < m_m1.size(); ++i)
        while (m_m1[i].index != m_m1[m_m1[i].index].index) {
            m_m1[i].a *= m_m1[m_m1[i].index].a;
            m_m1[i].index = m_m1[m_m1[i].index].index;
        }
    size_t n = 0;
    std::vector<size_t> group(m_m1.size(), noIndex);
    for (size_t i = 0; i < m_m1.size(); ++i)
        if (m_m1[i].index == i)
            group[i] = n++;
    std::vector<int> period(n, 0);
    for (size_t i = 0; i < m_m1.size(); ++i) {
        size_t root = m_m1[i].index;
        size_t g = group[root];
        period[g] = std::max(period[g], m_period[root]);
        m_m1[i].index = g;
    }
    m_period.swap(period);
    m_keep.assign(n, 0);
    for (size_t i = 0; i < m_initialLower.size(); ++i)
        if (!std::isnan(m_initialLower[i]) && m_m0[i] != noIndex)
            m_keep[m_m1[m_m0[i]].index] = 1;
    for (size_t i = 0; i < m_initialKeep.size(); ++i)
        if (m_initialKeep[i] && m_m0[i] != noIndex)
            m_keep[m_m1[m_m0[i]].index] = 1;
    m_m2.rows.resize(n);
    m_m2t.rows.resize(n);
    for (size_t i = 0; i < n; ++i) {
        m_m2.rows[i].push_back({ i, 1 });
        m_m2t.rows[i].push_back({ i, 1 });
    }
    m_eliminationNonZeros = n;
}

void MixedIntegerLeastSquares::finalizeM2()
{
    m_kernelSize = m_m2.rows.size();
    m_period.resize(m_kernelSize);
}

void MixedIntegerLeastSquares::applyRemoveColumn(const std::vector<Coeff>& row, size_t remove)
{
    const Coeff pivot = row[remove];
    std::vector<Coeff> replacement;
    replacement.reserve(row.size());
    for (size_t i = 0; i < row.size(); ++i)
        if (i != remove)
            replacement.push_back({ row[i].index, -row[i].a / pivot.a });
    const size_t zero = pivot.index;
    std::vector<Coeff> difference = replacement;
    add(&difference, zero, -1.0);
    const std::vector<Coeff> column = m_m2t.rows[zero];
    for (const Coeff& d : difference)
        axpy(&m_m2t.rows[d.index], column, d.a);
    for (const Coeff& source : column) {
        std::vector<Coeff>& target = m_m2.rows[source.index];
        m_eliminationNonZeros -= target.size();
        axpy(&target, difference, source.a);
        m_eliminationNonZeros += target.size();
    }
    if (m_eliminationNonZeros > maximumEliminationFill * m_m2.rows.size())
        m_eliminationOverBudget = true;
}

bool MixedIntegerLeastSquares::processConstraint(const std::vector<Coeff>& row)
{
    if (m_pass == 0) {
        if (row.size() == 1 && row[0].a != 0.0)
            m_m0[row[0].index] = noIndex;
        return true;
    }
    const std::vector<Coeff> r0 = throughM0(row);
    const std::vector<Coeff> r1 = throughM1(r0);
    if (r1.empty())
        return true;
    if (m_pass == 1) {
        if (r1.size() == 2 && std::fabs(std::fabs(r1[0].a) - 1.0) < 1e-10 && std::fabs(std::fabs(r1[1].a) - 1.0) < 1e-10) {
            const Coeff a = { r1[0].index, 1.0 };
            const Coeff b = { r1[1].index, -r1[0].a / r1[1].a };
            Coeff roots[2] = { a, b };
            for (Coeff& x : roots)
                while (x.index != m_m1[x.index].index) {
                    x.a *= m_m1[x.index].a;
                    x.index = m_m1[x.index].index;
                }
            if (m_period[roots[0].index] < m_period[roots[1].index])
                m_m1[roots[0].index] = { roots[1].index, roots[1].a * roots[0].a };
            else
                m_m1[roots[1].index] = { roots[0].index, roots[1].a * roots[0].a };
        }
        return true;
    }
    if (m_eliminationOverBudget)
        return true;
    const std::vector<Coeff> r2 = multiply(r1, m_m2);
    if (r2.empty())
        return true;
    if (m_pass == 2) {
        // A bounded variable is removed only when the row has no other:
        // rounding can hold a bound on a kernel variable only.
        const auto before = [this, &r2](size_t i, size_t j) {
            if (m_keep[r2[i].index] != m_keep[r2[j].index])
                return !m_keep[r2[i].index];
            return double(m_period[r2[i].index]) * std::fabs(r2[i].a) < double(m_period[r2[j].index]) * std::fabs(r2[j].a);
        };
        size_t remove = 0;
        for (size_t i = 1; i < r2.size(); ++i)
            if (before(i, remove))
                remove = i;
        applyRemoveColumn(r2, remove);
        return true;
    }
    return false;
}

void MixedIntegerLeastSquares::endPass(size_t pass)
{
    if (pass != m_pass)
        return;
    if (m_pass == 0)
        finalizeM0();
    else if (m_pass == 1)
        finalizeM1();
    else if (m_pass == 2)
        finalizeM2();
    ++m_pass;
}

void MixedIntegerLeastSquares::clearEnergy() { m_energy.clear(); }

void MixedIntegerLeastSquares::addEnergy(const std::vector<std::pair<size_t, double>>& c, double rhs, double weight)
{
    if (weight <= 0)
        return;
    Row row;
    row.rhs = rhs;
    row.weight = weight;
    row.coefficients.reserve(c.size());
    for (const auto& x : c)
        if (x.first < m_size && x.second != 0)
            row.coefficients.push_back({ x.first, x.second });
    normalize(&row.coefficients);
    if (!row.coefficients.empty())
        m_energy.push_back(std::move(row));
}

void MixedIntegerLeastSquares::addEnergy(size_t a, double ca, size_t b, double cb, double rhs, double weight)
{
    if (weight <= 0)
        return;
    Row row;
    row.rhs = rhs;
    row.weight = weight;
    row.coefficients.reserve(2);
    if (a < m_size && 0.0 != ca)
        row.coefficients.push_back({ a, ca });
    if (b < m_size && 0.0 != cb)
        row.coefficients.push_back({ b, cb });
    normalize(&row.coefficients);
    if (!row.coefficients.empty())
        m_energy.push_back(std::move(row));
}

void MixedIntegerLeastSquares::fixNextBatch(IterationStats* stats)
{
    // Greedy rounding (Bommes, Zimmer and Kobbelt 2009) in batches.  Each
    // pass fixes the unfixed integers whose relaxed values lie closest to
    // their lattice, then the next solve lets every other variable adapt to
    // them before it is rounded in turn.  Rounding everything after one
    // relaxed solve ignored how the integers pull on each other: it moved
    // translations by up to half their period (a whole quad), and it made
    // half of the flipped triangles of the final map on the corpus.
    //
    // A pass takes everything already within nearlyIntegral of a lattice
    // point, which rounding barely moves, plus the closest 1 / roundingBatches
    // of the integers that were not, counted at the first pass.  So the
    // rounding takes about roundingBatches refactorisations whatever the
    // island size.  Counting the nearly integral ones in the batch size made
    // the passes coarse where many integers start on the lattice (40 % of
    // them on the plane at 2000 quads, which then took 6 passes, not 10).
    // Ties are broken by index, so the result does not depend on anything
    // but the input.
    // The lattice value a variable is fixed at: the nearest one that is not
    // below its bound.
    const auto target = [this](size_t i) {
        const double period = double(m_period[i]);
        const double nearest = period * std::round(m_values[i] / period);
        if (nearest >= m_lower[i])
            return nearest;
        return period * std::ceil(m_lower[i] / period - 1e-9);
    };
    // A bounded variable whose relaxed value would round below its bound is
    // fixed at the bound at once, whatever the batch: the bound is active
    // (the relaxed optimum lies outside it), and everything else should
    // adapt to it before it is rounded in turn.
    for (size_t i = 0; i < m_kernelSize; ++i) {
        if (m_period[i] <= 0 || m_fixed[i] || std::isinf(m_lower[i]))
            continue;
        const double value = target(i);
        if (value == double(m_period[i]) * std::round(m_values[i] / double(m_period[i])))
            continue;
        m_fixed[i] = true;
        m_fixedValue[i] = value;
        ++m_raisedToBound;
        ++stats->newlyFixed;
    }
    // Research (TODO 5.7), all off by default:
    // AUTOREMESHER_ROUND_BATCHES=<n> replaces the 10 batches (1: everything
    // after one relaxed solve; a large n: one integer per solve).
    // AUTOREMESHER_ROUND_ORDER=smallfirst|largefirst fixes the integers of the
    // smallest (largest) period before all others, whatever their distance.
    // AUTOREMESHER_ROUND_DEBUG=1 prints, per pass and period, how far the
    // integers fixed in it were from their lattice and how far their fixed
    // value is from the relaxed solution before any rounding.
    const char* orderMode = std::getenv("AUTOREMESHER_ROUND_ORDER");
    const int order = nullptr == orderMode ? 0 : (std::string("smallfirst") == orderMode ? 1 : (std::string("largefirst") == orderMode ? -1 : 0));
    const bool debug = nullptr != std::getenv("AUTOREMESHER_ROUND_DEBUG");
    if (m_relaxedValues.empty())
        m_relaxedValues = m_values;
    int smallestPeriod = std::numeric_limits<int>::max(), largestPeriod = 0;
    for (size_t i = 0; i < m_kernelSize; ++i)
        if (m_period[i] > 0 && !m_fixed[i]) {
            smallestPeriod = std::min(smallestPeriod, m_period[i]);
            largestPeriod = std::max(largestPeriod, m_period[i]);
        }
    std::vector<std::pair<double, size_t>> candidates;
    for (size_t i = 0; i < m_kernelSize; ++i) {
        if (m_period[i] <= 0 || m_fixed[i])
            continue;
        const double x = m_values[i] / m_period[i];
        const bool later = (order > 0 && m_period[i] != smallestPeriod) || (order < 0 && m_period[i] != largestPeriod);
        // Fractions lie in [0, 0.5]: one more puts a variable behind all of the preferred period.
        candidates.push_back({ std::fabs(x - std::round(x)) + (later ? 1.0 : 0.0), i });
    }
    if (candidates.empty()) {
        if (stats->newlyFixed > 0)
            stats->meanRoundingShift /= (double)stats->newlyFixed;
        return;
    }
    std::sort(candidates.begin(), candidates.end());
    size_t nearly = 0;
    while (nearly < candidates.size() && candidates[nearly].first <= nearlyIntegral)
        ++nearly;
    if (0 == m_roundingBatch) {
        const char* batches = std::getenv("AUTOREMESHER_ROUND_BATCHES");
        const size_t passes = nullptr != batches && std::atoi(batches) > 0 ? (size_t)std::atoi(batches) : roundingBatches;
        m_roundingBatch = std::max<size_t>(1, (candidates.size() - nearly + passes - 1) / passes);
    }
    std::map<int, std::array<double, 5>> perPeriod;
    const size_t batch = nearly + m_roundingBatch;
    // Research (TODO 5.7): AUTOREMESHER_ROUND_LOOKAHEAD=<fraction of the
    // period>. An integer fixed from farther than that is close to a coin
    // flip; solveIteration() then also tries the lattice value on the other
    // side and keeps the one with the lower energy.
    const char* lookahead = std::getenv("AUTOREMESHER_ROUND_LOOKAHEAD");
    const double uncertainFrom = nullptr != lookahead ? std::atof(lookahead) : 0.0;
    m_uncertain.clear();
    for (size_t k = 0; k < candidates.size(); ++k) {
        if (k >= batch)
            break;
        const size_t i = candidates[k].second;
        m_fixed[i] = true;
        m_fixedValue[i] = target(i);
        if (uncertainFrom > 0.0 && (candidates[k].first >= 1.0 ? candidates[k].first - 1.0 : candidates[k].first) >= uncertainFrom) {
            const double period = double(m_period[i]);
            const double other = m_fixedValue[i] + (m_values[i] > m_fixedValue[i] ? period : -period);
            if (other >= m_lower[i])
                m_uncertain.push_back({ i, other });
        }
        const double fraction = candidates[k].first >= 1.0 ? candidates[k].first - 1.0 : candidates[k].first;
        const double shift = fraction * m_period[i];
        if (debug) {
            auto& row = perPeriod[m_period[i]];
            const double moved = std::fabs(m_fixedValue[i] - (i < m_relaxedValues.size() ? m_relaxedValues[i] : m_values[i]));
            row[0] += 1.0;
            row[1] += shift;
            row[2] = std::max(row[2], shift);
            row[3] += moved;
            row[4] = std::max(row[4], moved);
        }
        ++stats->newlyFixed;
        stats->maximumRoundingShift = std::max(stats->maximumRoundingShift, shift);
        stats->meanRoundingShift += shift;
    }
    stats->meanRoundingShift /= (double)stats->newlyFixed;
    if (debug)
        for (const auto& item : perPeriod)
            std::cerr << "rounding pass " << stats->iteration << " period " << item.first << ": fixed " << item.second[0]
                      << " from lattice mean " << item.second[1] / item.second[0] << " max " << item.second[2]
                      << " | from relaxed mean " << item.second[3] / item.second[0] << " max " << item.second[4] << std::endl;
}

size_t MixedIntegerLeastSquares::expectedRoundingPasses() { return roundingBatches; }

bool MixedIntegerLeastSquares::solveIteration()
{
    if (m_pass < 3 || m_kernelSize == 0 || m_eliminationOverBudget || m_systemReleased)
        return false;
    IterationStats& stats = m_lastIterationStats;
    stats = IterationStats();
    stats.iteration = m_iterationCount++;
    stats.kernelSize = m_kernelSize;
    stats.integerVariables = integerKernelVariableCount();
    for (size_t i = 0; i < m_fixed.size(); ++i)
        if (m_fixed[i])
            ++stats.fixedBefore;
    if (m_values.empty()) {
        m_values.assign(m_kernelSize, 0.0);
        m_fixed.assign(m_kernelSize, false);
        m_fixedValue.assign(m_kernelSize, 0.0);
    } else {
        fixNextBatch(&stats);
    }
    if (nullptr == m_system) {
        // Built once: fixing integers holds variables of the same system
        // and keeps its pattern, so later passes only refactorise.
        m_system.reset(new ConstrainedLeastSquares(m_kernelSize));
        m_energyIndices.clear();
        m_energyIndices.reserve(m_reducedEnergy.size());
        std::vector<std::pair<size_t, double>> coefficients;
        for (const Row& energy : m_reducedEnergy) {
            coefficients.clear();
            coefficients.reserve(energy.coefficients.size());
            for (const Coeff& coefficient : energy.coefficients)
                coefficients.push_back({ coefficient.index, coefficient.a });
            m_energyIndices.push_back(m_system->addEnergy(coefficients, energy.rhs, energy.weight));
        }
    }
    if (stats.newlyFixed > 0) {
        std::vector<std::pair<size_t, double>> fixed;
        fixed.reserve(stats.fixedBefore + stats.newlyFixed);
        for (size_t i = 0; i < m_kernelSize; ++i)
            if (m_fixed[i])
                fixed.push_back({ i, m_fixedValue[i] });
        m_system->fixVariables(fixed);
    }
    const bool solved = m_system->solve(&m_values);
    stats.solve = m_system->lastSolveStats();
    if (solved && !m_uncertain.empty()) {
        // Farthest from the lattice first (they were appended nearest first).
        const auto fixedList = [this] {
            std::vector<std::pair<size_t, double>> fixed;
            for (size_t i = 0; i < m_kernelSize; ++i)
                if (m_fixed[i])
                    fixed.push_back({ i, m_fixedValue[i] });
            return fixed;
        };
        double best = energy();
        std::vector<double> accepted = m_values;
        for (size_t k = m_uncertain.size(); k-- > 0;) {
            const size_t i = m_uncertain[k].first;
            const double kept = m_fixedValue[i];
            m_fixedValue[i] = m_uncertain[k].second;
            m_system->fixVariables(fixedList());
            ++stats.lookaheadTried;
            if (m_system->solve(&m_values) && energy() < best * (1.0 - 1e-9)) {
                best = energy();
                accepted = m_values;
                ++stats.lookaheadSwitched;
            } else {
                m_fixedValue[i] = kept;
            }
        }
        m_system->fixVariables(fixedList());
        m_values = accepted;
        m_uncertain.clear();
    }
    return solved;
}

bool MixedIntegerLeastSquares::scaleSolution(double factor)
{
    for (const bool fixed : m_fixed)
        if (fixed)
            return false;
    for (size_t k = 0; k < m_reducedEnergy.size(); ++k) {
        m_reducedEnergy[k].rhs *= factor;
        if (nullptr != m_system && k < m_energyIndices.size())
            m_system->setEnergyRightHandSide(m_energyIndices[k], m_reducedEnergy[k].rhs);
    }
    for (double& value : m_values)
        value *= factor;
    return true;
}

void MixedIntegerLeastSquares::releaseSystem()
{
    m_system.reset();
    std::vector<size_t>().swap(m_energyIndices);
    m_systemReleased = true;
}

bool MixedIntegerLeastSquares::converged() const
{
    if (m_values.empty())
        return false;
    for (size_t i = 0; i < m_kernelSize; ++i)
        if (m_period[i] > 0 && !m_fixed[i])
            return false;
    return true;
}

std::vector<MixedIntegerLeastSquares::Coeff> MixedIntegerLeastSquares::line(size_t i) const
{
    std::vector<Coeff> r = { { i, 1.0 } };
    r = throughM0(r);
    if (m_m1.empty())
        return r;
    r = throughM1(r);
    if (m_m2.rows.empty())
        return r;
    return multiply(r, m_m2);
}

double MixedIntegerLeastSquares::value(size_t i) const
{
    double v = 0;
    if (i >= m_size)
        return v;
    for (const Coeff& x : kernelLine(i))
        if (x.index < m_values.size())
            v += x.a * m_values[x.index];
    return v;
}

size_t MixedIntegerLeastSquares::kernelSize() const { return m_kernelSize; }

void MixedIntegerLeastSquares::kernelTerms(size_t i, std::vector<std::pair<size_t, double>>* terms) const
{
    terms->clear();
    if (i >= m_size)
        return;
    for (const Coeff& x : kernelLine(i))
        terms->push_back({ x.index, x.a });
}

bool MixedIntegerLeastSquares::kernelVariableFixed(size_t k) const
{
    return k < m_fixed.size() && m_fixed[k];
}

double MixedIntegerLeastSquares::kernelValue(size_t k) const
{
    return k < m_values.size() ? m_values[k] : 0.0;
}

bool MixedIntegerLeastSquares::setKernelValue(size_t k, double value)
{
    if (k >= m_values.size() || m_fixed[k])
        return false;
    m_values[k] = value;
    return true;
}

int MixedIntegerLeastSquares::kernelPeriod(size_t k) const
{
    return k < m_period.size() && k < m_kernelSize ? m_period[k] : 0;
}

double MixedIntegerLeastSquares::kernelLowerBound(size_t k) const
{
    return k < m_lower.size() ? m_lower[k] : -std::numeric_limits<double>::infinity();
}

size_t MixedIntegerLeastSquares::energyRowCount() const { return m_reducedEnergy.size(); }

void MixedIntegerLeastSquares::energyRow(size_t row, std::vector<std::pair<size_t, double>>* coefficients, double* rhs, double* weight) const
{
    coefficients->clear();
    const Row& r = m_reducedEnergy[row];
    for (const Coeff& c : r.coefficients)
        coefficients->push_back({ c.index, c.a });
    *rhs = r.rhs;
    *weight = r.weight;
}

bool MixedIntegerLeastSquares::fixKernelValue(size_t k, double value)
{
    if (k >= m_values.size() || m_fixed[k])
        return false;
    m_fixed[k] = true;
    m_fixedValue[k] = value;
    m_values[k] = value;
    return true;
}

size_t MixedIntegerLeastSquares::integerKernelVariableCount() const
{
    size_t count = 0;
    for (size_t i = 0; i < m_kernelSize; ++i)
        if (m_period[i] > 0)
            ++count;
    return count;
}

double MixedIntegerLeastSquares::integralityResidual() const
{
    double residual = 0.0;
    for (size_t i = 0; i < m_initialPeriod.size(); ++i) {
        const int period = m_initialPeriod[i];
        if (period <= 0)
            continue;
        const double x = value(i) / period;
        residual = std::max(residual, std::fabs(x - std::round(x)));
    }
    return residual;
}

double MixedIntegerLeastSquares::energy() const
{
    double total = 0.0;
    for (const Row& row : m_reducedEnergy) {
        double residual = -row.rhs;
        for (const Coeff& c : row.coefficients)
            if (c.index < m_values.size())
                residual += c.a * m_values[c.index];
        total += row.weight * residual * residual;
    }
    return total;
}

double MixedIntegerLeastSquares::constraintResidual(double tolerance, size_t* violatedCount) const
{
    double residual = 0.0;
    size_t violated = 0;
    for (size_t index = 0; index < recordedConstraintCount(); ++index) {
        double sum = 0.0;
        for (size_t k = m_constraintStart[index]; k < m_constraintStart[index + 1]; ++k)
            sum += m_constraintData[k].a * value(m_constraintData[k].index);
        const double magnitude = std::fabs(sum);
        residual = std::max(residual, magnitude);
        if (magnitude > tolerance)
            ++violated;
    }
    if (nullptr != violatedCount)
        *violatedCount = violated;
    return residual;
}

size_t MixedIntegerLeastSquares::originalIntegerVariableCount() const
{
    size_t count = 0;
    for (int p : m_initialPeriod)
        if (p > 0)
            ++count;
    return count;
}
}
