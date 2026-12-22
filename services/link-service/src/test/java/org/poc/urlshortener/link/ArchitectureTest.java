package org.poc.urlshortener.link;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.fields;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;
import static com.tngtech.archunit.library.GeneralCodingRules.NO_CLASSES_SHOULD_ACCESS_STANDARD_STREAMS;
import static com.tngtech.archunit.library.dependencies.SlicesRuleDefinition.slices;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.core.importer.ImportOption.DoNotIncludeTests;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.lang.ArchRule;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;

@AnalyzeClasses(packages = "org.poc.urlshortener.link", importOptions = DoNotIncludeTests.class)
class ArchitectureTest {

    @ArchTest
    static final ArchRule domain_shouldNotDependOnFrameworks = noClasses().that()
            .resideInAPackage("..domain..").should().dependOnClassesThat()
            .resideInAnyPackage("org.springframework..", "jakarta.persistence..",
                    "org.apache.kafka..", "java.sql..");

    @ArchTest
    static final ArchRule application_shouldNotDependOnAdapters = noClasses().that()
            .resideInAPackage("..application..").should().dependOnClassesThat()
            .resideInAPackage("..adapter..");

    @ArchTest
    static final ArchRule adapters_shouldNotDependOnEachOther = slices()
            .matching("..adapter.(*)..").should().notDependOnEachOther();

    @ArchTest
    static final ArchRule domainAndApplication_shouldNotDependOnRedis = noClasses().that()
            .resideInAnyPackage("..domain..", "..application..").should().dependOnClassesThat()
            .resideInAnyPackage("org.springframework.data.redis..", "io.lettuce..");

    @ArchTest
    static final ArchRule outAdapters_shouldNotDependOnEachOther = slices()
            .matching("..adapter.out.(*)..").should().notDependOnEachOther();

    @ArchTest
    static final ArchRule noFieldInjection = fields().should()
            .notBeAnnotatedWith(Autowired.class);

    @ArchTest
    static final ArchRule noSystemOut = NO_CLASSES_SHOULD_ACCESS_STANDARD_STREAMS;

    @ArchTest
    static final ArchRule noPackageCycles = slices()
            .matching("org.poc.urlshortener.link.(*)..").should().beFreeOfCycles();

    @Test
    void should_failRule_when_ruleMatchesNoClasses() {
        final var classes = new ClassFileImporter().importPackages("org.poc.urlshortener.link");
        final var vacuous = noClasses().that().resideInAPackage("..doesnotexist..")
                .should().accessClassesThat().resideInAPackage("..");

        assertThatThrownBy(() -> vacuous.check(classes)).isInstanceOf(AssertionError.class);
    }
}
