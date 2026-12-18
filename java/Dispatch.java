import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Queue;
import java.util.StringTokenizer;
import java.util.TreeMap;

public final class Dispatch {
    private Dispatch() {}

    static final class Edge {
        final int crew;
        final int minutes;

        Edge(int crew, int minutes) {
            this.crew = crew;
            this.minutes = minutes;
        }
    }

    static final class Ticket {
        final int id;
        final int remaining;
        final List<Edge> options = new ArrayList<>();

        Ticket(int id, int remaining) {
            this.id = id;
            this.remaining = remaining;
        }
    }

    interface Planner {
        Map<Integer, Integer> assign(List<Ticket> jobs);
    }

    abstract static class OrderedPlanner implements Planner {
        @Override
        public final Map<Integer, Integer> assign(List<Ticket> jobs) {
            List<Ticket> order = new ArrayList<>(jobs);
            order.sort(Comparator.comparingInt((Ticket t) -> t.remaining)
                    .thenComparingInt(t -> t.id));
            Map<Integer, List<Edge>> graph = new HashMap<>();
            for (Ticket ticket : order) {
                List<Edge> edges = new ArrayList<>();
                for (Edge edge : ticket.options) {
                    if (edge.minutes <= ticket.remaining) {
                        edges.add(edge);
                    }
                }
                edges.sort(Comparator.comparingInt((Edge e) -> e.minutes)
                        .thenComparingInt(e -> e.crew));
                graph.put(ticket.id, edges);
            }
            return match(order, graph);
        }

        abstract Map<Integer, Integer> match(List<Ticket> order, Map<Integer, List<Edge>> graph);
    }

    static final class PathPlanner extends OrderedPlanner {
        @Override
        Map<Integer, Integer> match(List<Ticket> order, Map<Integer, List<Edge>> graph) {
            Map<Integer, Integer> plan = new HashMap<>();
            Map<Integer, Integer> owner = new HashMap<>();
            for (Ticket ticket : order) {
                augment(ticket.id, graph, owner, plan);
            }
            return plan;
        }

        private void augment(int root, Map<Integer, List<Edge>> graph,
                             Map<Integer, Integer> owner, Map<Integer, Integer> plan) {
            Queue<Integer> queue = new ArrayDeque<>();
            Map<Integer, Integer> parent = new HashMap<>();
            queue.add(root);
            while (!queue.isEmpty()) {
                int ticket = queue.remove();
                for (Edge edge : graph.get(ticket)) {
                    if (parent.putIfAbsent(edge.crew, ticket) != null) {
                        continue;
                    }
                    if (owner.containsKey(edge.crew)) {
                        queue.add(owner.get(edge.crew));
                        continue;
                    }
                    Integer crew = edge.crew;
                    while (crew != null) {
                        int job = parent.get(crew);
                        owner.put(crew, job);
                        crew = plan.put(job, crew);
                    }
                    return;
                }
            }
        }
    }

    private static int[] numbers(BufferedReader reader, int size) throws IOException {
        String line = reader.readLine();
        if (line == null) {
            throw new IOException("Incomplete dispatch round");
        }
        StringTokenizer parts = new StringTokenizer(line);
        if (parts.countTokens() != size) {
            throw new IOException("Wrong number of columns");
        }
        int[] values = new int[size];
        for (int i = 0; i < size; i++) {
            values[i] = Integer.parseInt(parts.nextToken());
        }
        return values;
    }

    private static volatile int checksum;

    public static void main(String[] args) throws IOException {
        BufferedReader reader = new BufferedReader(
                new InputStreamReader(System.in, StandardCharsets.US_ASCII));
        Planner planner = new PathPlanner();
        String header;
        while ((header = reader.readLine()) != null) {
            int[] counts = Arrays.stream(header.split(" ")).mapToInt(Integer::parseInt).toArray();
            Map<Integer, Ticket> index = new HashMap<>();
            for (int i = 0; i < counts[0]; i++) {
                int[] row = numbers(reader, 2);
                index.put(row[0], new Ticket(row[0], row[1]));
            }
            for (int i = 0; i < counts[1]; i++) {
                int[] row = numbers(reader, 3);
                index.get(row[0]).options.add(new Edge(row[1], row[2]));
            }
            List<Ticket> jobs = new ArrayList<>(index.values());
            Map<Integer, Integer> plan = planner.assign(jobs);
            StringBuilder output = new StringBuilder();
            for (Map.Entry<Integer, Integer> pair : new TreeMap<>(plan).entrySet()) {
                output.append(pair.getKey()).append('=').append(pair.getValue()).append(' ');
            }
            if (counts[2] > 0) {
                for (int i = 0; i < 50; i++) {
                    checksum += planner.assign(jobs).size();
                }
                for (int i = 0; i < counts[2]; i++) {
                    long start = System.nanoTime();
                    Map<Integer, Integer> result = planner.assign(jobs);
                    long elapsed = System.nanoTime() - start;
                    checksum += result.size();
                    output.append('@').append(elapsed).append(' ');
                }
            }
            System.out.println(output.toString().trim());
        }
    }
}
