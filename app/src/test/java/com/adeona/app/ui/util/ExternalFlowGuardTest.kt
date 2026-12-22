package com.adeona.app.ui.util

import org.junit.After
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ExternalFlowGuardTest {

    @After
    fun tearDown() {
        ExternalFlowGuard.reset()
    }

    @Test
    fun startsInactiveAndBecomesActiveAfterBegin() {
        ExternalFlowGuard.reset()
        assertFalse(ExternalFlowGuard.isActive())

        ExternalFlowGuard.begin()
        assertTrue(ExternalFlowGuard.isActive())
    }

    @Test
    fun nestedFlowsStayActiveUntilAllEnd() {
        ExternalFlowGuard.reset()

        ExternalFlowGuard.begin()
        ExternalFlowGuard.begin()
        ExternalFlowGuard.end()
        assertTrue(ExternalFlowGuard.isActive())

        ExternalFlowGuard.end()
        assertFalse(ExternalFlowGuard.isActive())
    }

    @Test
    fun extraEndCallsDoNotGoNegative() {
        ExternalFlowGuard.reset()

        ExternalFlowGuard.end()
        ExternalFlowGuard.end()
        assertFalse(ExternalFlowGuard.isActive())

        ExternalFlowGuard.begin()
        assertTrue(ExternalFlowGuard.isActive())
    }

    @Test
    fun resetClearsActiveFlows() {
        ExternalFlowGuard.reset()

        ExternalFlowGuard.begin()
        ExternalFlowGuard.begin()
        ExternalFlowGuard.reset()
        assertFalse(ExternalFlowGuard.isActive())
    }
}
