package com.smartpos.payment;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.ActiveProfiles;

/** Boots the full context: Flyway migrations must match the entities (ddl-auto=validate), security and scheduling must wire. */
@SpringBootTest
@ActiveProfiles("test")
class PaymentApplicationTests {

	@Test
	void contextLoads() {
	}

}
