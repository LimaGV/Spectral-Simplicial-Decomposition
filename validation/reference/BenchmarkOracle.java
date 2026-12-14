// DSE validation adapter; MOEA Framework 5.1 is an external LGPL dependency.
// No benchmark implementation is duplicated here.
package dse.validation;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import org.moeaframework.core.Solution;
import org.moeaframework.core.variable.RealVariable;
import org.moeaframework.problem.Problem;
import org.moeaframework.problem.DTLZ.DTLZ7;
import org.moeaframework.problem.WFG.WFG4;

public class BenchmarkOracle {
    public static void main(String[] args) throws Exception {
        Locale.setDefault(Locale.ROOT);
        Problem problem = switch (args[0]) {
            case "dtlz7" -> new DTLZ7(27, 8);
            case "wfg4" -> new WFG4(14, 10, 8);
            default -> throw new IllegalArgumentException(args[0]);
        };
        try (BufferedReader input = Files.newBufferedReader(Path.of(args[1]));
             PrintWriter output = new PrintWriter(Files.newBufferedWriter(Path.of(args[2])))) {
            String line;
            while ((line = input.readLine()) != null) {
                double[] x = Arrays.stream(line.split(",")).mapToDouble(Double::parseDouble).toArray();
                Solution solution = problem.newSolution();
                RealVariable.setReal(solution, x);
                problem.evaluate(solution);
                double[] f = solution.getObjectiveValues();
                for (int i = 0; i < f.length; i++) {
                    if (i > 0) output.print(",");
                    output.print(Double.toString(f[i]));
                }
                output.println();
            }
        }
        problem.close();
    }
}
