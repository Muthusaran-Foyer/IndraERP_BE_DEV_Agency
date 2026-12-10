from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema

from .dashboard_serializers import (
    ExecutiveDashboardFilterRequestSerializer,
    ExecutiveDashboardBaseResponseSerializer,
)
from .dashboard_selectors import ExecutiveDashboardSelector


class ExecutiveDashboardSummaryCardsAPIView(APIView):
    """
    API 1: Top KPI Summary Cards
    Returns 6 top KPI summary cards (Total Revenue, Pending Debit Notes, Pending Invoices, Total Shipments, Top Customer, Top Salesman).
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ExecutiveDashboardFilterRequestSerializer,
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns Top KPI summary cards for Executive Dashboard (Store, Agency, Trading)."
    )
    def post(self, request, *args, **kwargs):
        serializer = ExecutiveDashboardFilterRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        filters = ExecutiveDashboardSelector.parse_filters(serializer.validated_data)
        cards_data = ExecutiveDashboardSelector.get_summary_cards(filters)
        return Response({"status": "success", "data": cards_data}, status=status.HTTP_200_OK)

    @extend_schema(
        parameters=[ExecutiveDashboardFilterRequestSerializer],
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns Top KPI summary cards via GET query parameters."
    )
    def get(self, request, *args, **kwargs):
        filters = ExecutiveDashboardSelector.parse_filters(request.query_params)
        cards_data = ExecutiveDashboardSelector.get_summary_cards(filters)
        return Response({"status": "success", "data": cards_data}, status=status.HTTP_200_OK)


class ExecutiveDashboardRevenueTrendAPIView(APIView):
    """
    API 2: Revenue Trend & Currency Breakdown
    Returns monthly multi-currency line trend and currency donut breakdown data.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ExecutiveDashboardFilterRequestSerializer,
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns Revenue Trend (Monthly) and Revenue by Currency Donut breakdown."
    )
    def post(self, request, *args, **kwargs):
        serializer = ExecutiveDashboardFilterRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        filters = ExecutiveDashboardSelector.parse_filters(serializer.validated_data)
        trend_data = ExecutiveDashboardSelector.get_revenue_trend(filters)
        return Response({"status": "success", "data": trend_data}, status=status.HTTP_200_OK)

    @extend_schema(
        parameters=[ExecutiveDashboardFilterRequestSerializer],
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns Revenue Trend & Currency Breakdown via GET query parameters."
    )
    def get(self, request, *args, **kwargs):
        filters = ExecutiveDashboardSelector.parse_filters(request.query_params)
        trend_data = ExecutiveDashboardSelector.get_revenue_trend(filters)
        return Response({"status": "success", "data": trend_data}, status=status.HTTP_200_OK)


class ExecutiveDashboardDepartmentPerformanceAPIView(APIView):
    """
    API 3: Department Performance Comparison
    Returns Target vs Actual performance comparisons across departments.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ExecutiveDashboardFilterRequestSerializer,
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns Department Performance target vs actual bar chart dataset."
    )
    def post(self, request, *args, **kwargs):
        serializer = ExecutiveDashboardFilterRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        filters = ExecutiveDashboardSelector.parse_filters(serializer.validated_data)
        dept_data = ExecutiveDashboardSelector.get_department_performance(filters)
        return Response({"status": "success", "data": dept_data}, status=status.HTTP_200_OK)

    @extend_schema(
        parameters=[ExecutiveDashboardFilterRequestSerializer],
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns Department Performance dataset via GET query parameters."
    )
    def get(self, request, *args, **kwargs):
        filters = ExecutiveDashboardSelector.parse_filters(request.query_params)
        dept_data = ExecutiveDashboardSelector.get_department_performance(filters)
        return Response({"status": "success", "data": dept_data}, status=status.HTTP_200_OK)


class ExecutiveDashboardTopPerformersAPIView(APIView):
    """
    API 4: Top Performers (Top 5 Salesmen & Top 5 Customers)
    Returns horizontal bar chart datasets for Top 5 Sales Executives and Top 5 Customer Accounts by revenue.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ExecutiveDashboardFilterRequestSerializer,
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns Top 5 Salesmen and Top 5 Customers datasets."
    )
    def post(self, request, *args, **kwargs):
        serializer = ExecutiveDashboardFilterRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        filters = ExecutiveDashboardSelector.parse_filters(serializer.validated_data)
        performers_data = ExecutiveDashboardSelector.get_top_performers(filters)
        return Response({"status": "success", "data": performers_data}, status=status.HTTP_200_OK)

    @extend_schema(
        parameters=[ExecutiveDashboardFilterRequestSerializer],
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns Top Performers datasets via GET query parameters."
    )
    def get(self, request, *args, **kwargs):
        filters = ExecutiveDashboardSelector.parse_filters(request.query_params)
        performers_data = ExecutiveDashboardSelector.get_top_performers(filters)
        return Response({"status": "success", "data": performers_data}, status=status.HTTP_200_OK)


class ExecutiveDashboardProductCountryAnalyticsAPIView(APIView):
    """
    API 5: Product Revenue Trend & Country Revenue Breakdown
    Returns monthly revenue line trend by product line and country revenue table dataset.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ExecutiveDashboardFilterRequestSerializer,
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns Product Revenue Trend (Monthly) and Revenue by Country breakdown table."
    )
    def post(self, request, *args, **kwargs):
        serializer = ExecutiveDashboardFilterRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        filters = ExecutiveDashboardSelector.parse_filters(serializer.validated_data)
        prod_data = ExecutiveDashboardSelector.get_product_country_analytics(filters)
        return Response({"status": "success", "data": prod_data}, status=status.HTTP_200_OK)

    @extend_schema(
        parameters=[ExecutiveDashboardFilterRequestSerializer],
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns Product & Country Analytics via GET query parameters."
    )
    def get(self, request, *args, **kwargs):
        filters = ExecutiveDashboardSelector.parse_filters(request.query_params)
        prod_data = ExecutiveDashboardSelector.get_product_country_analytics(filters)
        return Response({"status": "success", "data": prod_data}, status=status.HTTP_200_OK)


class ExecutiveDashboardQuickInsightsAPIView(APIView):
    """
    API 6: Executive Quick Insights
    Returns AI-generated actionable executive bullet points.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ExecutiveDashboardFilterRequestSerializer,
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns list of Executive Quick Insights."
    )
    def post(self, request, *args, **kwargs):
        serializer = ExecutiveDashboardFilterRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        filters = ExecutiveDashboardSelector.parse_filters(serializer.validated_data)
        insights_data = ExecutiveDashboardSelector.get_quick_insights(filters)
        return Response({"status": "success", "data": insights_data}, status=status.HTTP_200_OK)

    @extend_schema(
        parameters=[ExecutiveDashboardFilterRequestSerializer],
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns Executive Quick Insights via GET query parameters."
    )
    def get(self, request, *args, **kwargs):
        filters = ExecutiveDashboardSelector.parse_filters(request.query_params)
        insights_data = ExecutiveDashboardSelector.get_quick_insights(filters)
        return Response({"status": "success", "data": insights_data}, status=status.HTTP_200_OK)


class ConsolidatedExecutiveDashboardAPIView(APIView):
    """
    Master API: Consolidated Executive Overview Dashboard
    Aggregates all 6 dashboard widget datasets into a single response payload matching the wireframe layout.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ExecutiveDashboardFilterRequestSerializer,
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns full consolidated executive overview dataset matching wireframe layout."
    )
    def post(self, request, *args, **kwargs):
        serializer = ExecutiveDashboardFilterRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        filters = ExecutiveDashboardSelector.parse_filters(serializer.validated_data)

        response_data = {
            "filters_applied": serializer.validated_data,
            "top_kpi_cards": ExecutiveDashboardSelector.get_summary_cards(filters),
            "charts": {
                **ExecutiveDashboardSelector.get_revenue_trend(filters),
                "department_performance": ExecutiveDashboardSelector.get_department_performance(filters),
                **ExecutiveDashboardSelector.get_top_performers(filters),
                **ExecutiveDashboardSelector.get_product_country_analytics(filters),
            },
            "quick_insights": ExecutiveDashboardSelector.get_quick_insights(filters),
        }
        return Response({"status": "success", "data": response_data}, status=status.HTTP_200_OK)

    @extend_schema(
        parameters=[ExecutiveDashboardFilterRequestSerializer],
        responses={200: ExecutiveDashboardBaseResponseSerializer},
        description="Returns full consolidated executive overview dataset via GET query parameters."
    )
    def get(self, request, *args, **kwargs):
        filters = ExecutiveDashboardSelector.parse_filters(request.query_params)
        response_data = {
            "filters_applied": request.query_params.dict(),
            "top_kpi_cards": ExecutiveDashboardSelector.get_summary_cards(filters),
            "charts": {
                **ExecutiveDashboardSelector.get_revenue_trend(filters),
                "department_performance": ExecutiveDashboardSelector.get_department_performance(filters),
                **ExecutiveDashboardSelector.get_top_performers(filters),
                **ExecutiveDashboardSelector.get_product_country_analytics(filters),
            },
            "quick_insights": ExecutiveDashboardSelector.get_quick_insights(filters),
        }
        return Response({"status": "success", "data": response_data}, status=status.HTTP_200_OK)
