// Validation adapter only; MOEA Framework 5.1 remains an external dependency.
import java.io.*;
import java.nio.file.*;
import java.util.*;
import org.moeaframework.core.Solution;
import org.moeaframework.core.variable.RealVariable;
import org.moeaframework.problem.DTLZ.DTLZ1;

public class DTLZ1Oracle {
    public static void main(String[] args) throws Exception {
        Locale.setDefault(Locale.ROOT);
        try (DTLZ1 problem = new DTLZ1(12, 8);
             BufferedReader input = Files.newBufferedReader(Path.of(args[0]));
             PrintWriter output = new PrintWriter(Files.newBufferedWriter(Path.of(args[1])))) {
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
    }
}
